#!/usr/bin/env python3
"""aim: harness for the AIM-PRO prototype roadmap.

Sources of truth (edited only through this tool, except to add steps):
  docs/plans/steps.json       steps S01…, owner checks C1…, milestones M1…
  docs/plans/decisions.json   decisions D… (open, proposed, accepted, rejected)
Generated (never edit by hand):
  docs/plans/STATUS.md, docs/plans/DECISIONS.md and the marked blocks of
  docs/plans/prototype-roadmap.md.
Handoffs stay one file per chat: docs/plans/handoffs/chat-NN.md.

Standard library only. Run `./aim help` from the repository root (or a worktree).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shlex
import subprocess
import sys
import textwrap
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(os.environ.get("AIM_ROOT") or Path(__file__).resolve().parent.parent.parent)
PLANS = ROOT / "docs" / "plans"
STEPS = PLANS / "steps.json"
DECISIONS = PLANS / "decisions.json"
STATUS_MD = PLANS / "STATUS.md"
DECISIONS_MD = PLANS / "DECISIONS.md"
ROADMAP = PLANS / "prototype-roadmap.md"
HANDOFFS = PLANS / "handoffs"
GUIDE = PLANS / "harness-guide.md"
CONFIG = ROOT / "tools" / "harness" / "config.json"
PROMPTS = ROOT / "var" / "prompts"

STATES = ["todo", "in_progress", "blocked", "review", "done", "skipped"]
ICON = {"todo": "·", "in_progress": "▶", "blocked": "■", "review": "◆", "done": "✓", "skipped": "–"}
FINISHED = {"done", "skipped"}
DECISION_STATES = ["open", "proposed", "accepted", "rejected", "superseded"]
DECIDED = {"accepted", "rejected", "superseded"}
HANDOFF_SECTIONS = ["## Summary", "## Baseline verified", "## What was built", "## Verification",
                    "## Findings", "## Open decisions", "## Next step"]
TODO_MARK = "TODO(aim)"

# ----------------------------------------------------------------- data access


def now() -> str:
    return dt.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M")


def today_words() -> str:
    d = dt.date.today()
    return f"{d.day} {d.strftime('%B %Y')}"


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def load() -> dict:
    return read_json(STEPS)


def load_decisions() -> dict:
    return read_json(DECISIONS)


def save(data: dict | None = None, decisions: dict | None = None) -> None:
    if data is not None:
        write_json(STEPS, data)
    if decisions is not None:
        write_json(DECISIONS, decisions)
    render()


def config() -> dict:
    return read_json(CONFIG)


def items(data: dict) -> list[dict]:
    """Steps and owner checks, in one id space."""
    return data["steps"] + data.get("checks", [])


def is_check(item: dict) -> bool:
    return item["id"].startswith("C")


def item_by_id(data: dict, iid: str) -> dict:
    for t in items(data):
        if t["id"].lower() == iid.lower():
            return t
    sys.exit(f"Unknown step or check {iid}. Run ./aim status to see the ids.")


def decision_by_id(dec: dict, did: str, required: bool = True) -> dict | None:
    for d in dec["decisions"]:
        if d["id"].lower() == did.lower():
            return d
    if required:
        sys.exit(f"Unknown decision {did}. Run ./aim decisions --all.")
    return None


def deps_open(data: dict, item: dict, dec: dict | None = None) -> list[str]:
    status = {t["id"]: t["status"] for t in items(data)}
    waiting = [d for d in item.get("depends_on", []) if status.get(d) not in FINISHED]
    dec = dec or load_decisions()
    for did in item.get("decisions", []):
        d = decision_by_id(dec, did, required=False)
        if d is None or d["status"] != "accepted":
            waiting.append(did)
    return waiting


def ready(data: dict, dec: dict) -> list[dict]:
    return [t for t in items(data) if t["status"] == "todo" and not deps_open(data, t, dec)]


def gh_link(kind: str, n: int) -> str:
    base = f"https://github.com/{config()['github']}"
    return f"[#{n}]({base}/{'pull' if kind == 'pr' else 'issues'}/{n})"


def handoff_files() -> list[tuple[int, Path]]:
    out = []
    for p in HANDOFFS.glob("chat-*.md"):
        m = re.fullmatch(r"chat-(\d+)\.md", p.name)
        if m:
            out.append((int(m.group(1)), p))
    return sorted(out)


def next_chat_number(data: dict) -> int:
    numbers = [n for n, _ in handoff_files()]
    for t in data["steps"]:
        numbers += t.get("chats", [])
    numbers += chats_in_other_worktrees()
    return max(numbers, default=0) + 1


def chats_in_other_worktrees() -> list[int]:
    """Chat numbers claimed or handed off in the other worktrees of the repository.

    Steps claimed in parallel all start from the same `main`, so the plan of one worktree does not see the
    claims of the others; without this they would all take the same chat number.
    """
    numbers: list[int] = []
    for tree in worktree_list():
        path = tree.get("path")
        if tree.get("prunable") or not path or path.resolve() == ROOT.resolve():
            continue
        plans = path / "docs" / "plans"
        try:
            steps = json.loads((plans / "steps.json").read_text(encoding="utf-8")).get("steps", [])
        except (OSError, ValueError, AttributeError):
            steps = []
        for t in steps:
            numbers += [n for n in t.get("chats", []) if isinstance(n, int)]
        for h in (plans / "handoffs").glob("chat-*.md"):
            m = re.fullmatch(r"chat-(\d+)\.md", h.name)
            if m:
                numbers.append(int(m.group(1)))
    return numbers


def handoff_path(n: int) -> Path:
    return HANDOFFS / f"chat-{n:02d}.md"


def roadmap_section(step_id: str) -> str:
    """The `### <id> — …` section of the roadmap: the guidance of the step."""
    text = ROADMAP.read_text(encoding="utf-8")
    m = re.search(rf"(?ms)^### {re.escape(step_id)} — .*?(?=^### |^## |\Z)", text)
    return m.group(0).strip() if m else ""


def roadmap_part(heading: str) -> str:
    text = ROADMAP.read_text(encoding="utf-8")
    m = re.search(rf"(?ms)^## {re.escape(heading)}.*?(?=^## |\Z)", text)
    return m.group(0).strip() if m else ""


def owner_only(args, what: str) -> None:
    """Soft guard: owner actions run in the owner's terminal, never from an agent's tool call."""
    if getattr(args, "yes", False):
        return
    if not sys.stdin.isatty():
        sys.exit(f"{what} is the owner's action. Agents never run it (AGENTS.md). "
                 "Owner: run it in your own terminal, or add --yes.")
    answer = input(f"{what}? [y/N] ").strip().lower()
    if answer not in ("y", "yes", "s", "si", "sì"):
        sys.exit("Nothing changed.")

# ----------------------------------------------------------------- rendering


def step_state_text(t: dict) -> str:
    if t["status"] == "done":
        prs = t.get("prs", [])
        return "done" + (f": PR{'s' if len(prs) > 1 else ''} " + ", ".join(f"#{p}" for p in prs) if prs else "")
    if t["status"] == "review":
        return "review" + (f": PR #{t['prs'][-1]}" if t.get("prs") else "")
    if t["status"] == "blocked":
        return "blocked" + (f": {t['blocked_reason']}" if t.get("blocked_reason") else "")
    if t["status"] == "in_progress":
        return f"in progress ({t.get('owner') or '?'})"
    return t["status"]


def depends_text(t: dict) -> str:
    parts = list(t.get("depends_on", [])) + list(t.get("decisions", []))
    if t.get("depends_note"):
        parts.append(t["depends_note"])
    return ", ".join(parts) or "—"


def roadmap_steps_table(data: dict) -> str:
    lines = ["| Step | Role-plan phase | Result | Depends on | Status |", "| --- | --- | --- | --- | --- |"]
    for t in data["steps"]:
        if t["id"].startswith("I"):
            continue  # investigations are listed in STATUS.md, not in the roadmap
        lines.append(f"| {t['id']} | {t.get('phase') or '—'} | {t['title']} | {depends_text(t)} | {step_state_text(t)} |")
    return "\n".join(lines)


def roadmap_decisions_block(dec: dict) -> str:
    lines = ["Decisions waiting for the owner and open decisions. The full log, with every accepted decision, is",
             "[DECISIONS.md](DECISIONS.md).", "",
             "| Id | Status | Question or proposal | Blocks |", "| --- | --- | --- | --- |"]
    for d in dec["decisions"]:
        if d["status"] in ("open", "proposed"):
            text = d.get("proposal") if d["status"] == "proposed" else d.get("question")
            lines.append(f"| {d['id']} | {d['status']} | {cell(text or '')} | {cell(d.get('blocks') or '—')} |")
    return "\n".join(lines)


def replace_block(text: str, name: str, body: str) -> str:
    start, end = f"<!-- aim:{name} start: generated by ./aim, do not edit -->", f"<!-- aim:{name} end -->"
    pattern = re.compile(rf"(?s){re.escape(start)}.*?{re.escape(end)}")
    if not pattern.search(text):
        return text
    return pattern.sub(lambda _m: f"{start}\n{body}\n{end}", text)


def cell(s: str) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def decisions_md(dec: dict) -> str:
    lines = ["# Decisions", "",
             "Generated by `./aim` from `docs/plans/decisions.json`. Do not edit by hand: agents propose with",
             "`./aim propose`, the owner answers with `./aim accept` or `./aim reject` (see the",
             "[harness guide](harness-guide.md)).", ""]
    groups = [("Waiting for the owner", "proposed"), ("Open", "open"), ("Accepted", "accepted"),
              ("Rejected", "rejected"), ("Superseded", "superseded")]
    for title, state in groups:
        rows = [d for d in dec["decisions"] if d["status"] == state]
        if not rows:
            continue
        lines += [f"## {title}", ""]
        if state == "open":
            lines += ["| Id | Question | Blocks | Brief |", "| --- | --- | --- | --- |"]
            for d in rows:
                brief = f"[{Path(d['brief']).name}]({os.path.relpath(ROOT / d['brief'], PLANS)})" if d.get("brief") else "—"
                lines.append(f"| {d['id']} | {cell(d.get('question', ''))} | {cell(d.get('blocks') or '—')} | {brief} |")
        elif state == "proposed":
            lines += ["| Id | Question | Proposal | Why | Proposed by |", "| --- | --- | --- | --- | --- |"]
            for d in rows:
                lines.append(f"| {d['id']} | {cell(d.get('question') or '—')} | {cell(d.get('proposal', ''))} | "
                             f"{cell(d.get('why') or '—')} | {cell(d.get('proposed_by') or '—')} |")
        else:
            lines += ["| Id | Decision | Date | Note |", "| --- | --- | --- | --- |"]
            for d in rows:
                text = d.get("decision") or d.get("proposal") or d.get("question") or ""
                if d.get("topic"):
                    text = f"**{d['topic']}.** {text}"
                note = d.get("note") or d.get("why") or ""
                if d.get("history"):
                    note = (note + "; earlier: " if note else "Earlier: ") + " / ".join(d["history"])
                lines.append(f"| {d['id']} | {cell(text)} | {cell(d.get('date') or '')} | {cell(note)} |")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def latest_handoffs(n: int) -> list[tuple[int, Path, str]]:
    out = []
    for num, p in handoff_files()[-n:][::-1]:
        first = p.read_text(encoding="utf-8").splitlines()[0].lstrip("# ").strip()
        out.append((num, p, first))
    return out


def status_md(data: dict, dec: dict) -> str:
    lines = ["# Status", "",
             "Generated by `./aim` from `docs/plans/steps.json`, `docs/plans/decisions.json` and the handoffs.",
             "Do not edit by hand. See the [harness guide](harness-guide.md).", "",
             "Legend: · todo  ▶ in progress  ■ blocked  ◆ review (PR open)  ✓ done  – skipped", "",
             "## Milestones", "", "| Milestone | Progress | Open | Goal |", "| --- | --- | --- | --- |"]
    status = {t["id"]: t["status"] for t in items(data)}
    for mid, m in data["milestones"].items():
        done = sum(1 for x in m["steps"] if status.get(x) in FINISHED)
        open_ = [x for x in m["steps"] if status.get(x) not in FINISHED]
        lines.append(f"| {mid} | {done}/{len(m['steps'])} | {', '.join(open_) or '—'} | {m['title']} |")
    active = [t for t in items(data) if t["status"] in ("in_progress", "review", "blocked")]
    lines += ["", "## Active", ""]
    lines += [f"- {ICON[t['status']]} **{t['id']}** {step_state_text(t)}" for t in active] or ["- nothing in progress"]
    lines += ["", "## Ready to start", ""]
    r = ready(data, dec)
    lines += [f"- **{t['id']}** {'(owner check) ' if is_check(t) else ''}{plain(t['title'])}" for t in r] \
        or ["- nothing: every open step waits on a step, a check or a decision"]
    waiting = [d for d in dec["decisions"] if d["status"] == "proposed"]
    lines += ["", "## Decisions waiting for the owner", ""]
    lines += [f"- **{d['id']}** {plain(d.get('proposal', ''))}" for d in waiting] or ["- none"]
    lines += ["", "## Steps", "", "| | Step | Title | Depends on | Chats | Status |", "| --- | --- | --- | --- | --- | --- |"]
    for t in data["steps"]:
        chats = ", ".join(str(c) for c in t.get("chats", [])) or "—"
        lines.append(f"| {ICON[t['status']]} | {t['id']} | {t['title']} | {depends_text(t)} | {chats} | {step_state_text(t)} |")
    lines += ["", "## Owner checks", "", "| | Check | Title | Depends on | Status |", "| --- | --- | --- | --- | --- |"]
    for t in data.get("checks", []):
        lines.append(f"| {ICON[t['status']]} | {t['id']} | {t['title']} | {depends_text(t)} | {t['status']} |")
    lines += ["", "## Latest handoffs", ""]
    for num, p, first in latest_handoffs(5):
        lines.append(f"- [chat-{num:02d}](handoffs/{p.name}): {first}")
    return "\n".join(lines) + "\n"


def plain(s: str) -> str:
    return re.sub(r"\*\*(.*?)\*\*", r"\1", s)


def rendered(data: dict | None = None, dec: dict | None = None) -> dict[Path, str]:
    data = data or load()
    dec = dec or load_decisions()
    roadmap = ROADMAP.read_text(encoding="utf-8")
    roadmap = replace_block(roadmap, "steps", roadmap_steps_table(data))
    roadmap = replace_block(roadmap, "decisions", roadmap_decisions_block(dec))
    return {STATUS_MD: status_md(data, dec), DECISIONS_MD: decisions_md(dec), ROADMAP: roadmap}


def render(data: dict | None = None, dec: dict | None = None) -> None:
    for path, text in rendered(data, dec).items():
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            path.write_text(text, encoding="utf-8")

# ----------------------------------------------------------------- board commands


def line_for(data: dict, t: dict, dec: dict) -> str:
    waits = deps_open(data, t, dec)
    tail = f"  ← {', '.join(waits)}" if waits and t["status"] == "todo" else ""
    who = f" [{t['owner']}]" if t.get("owner") and t["status"] in ("in_progress", "review") else ""
    size = f" [{t['complexity']}]" if t.get("complexity") and t["status"] not in FINISHED else ""
    return f"  {ICON[t['status']]} {t['id']:<6} {plain(t['title'])[:90]}{size}{who}{tail}"


def cmd_status(args) -> None:
    data, dec = load(), load_decisions()
    render(data, dec)
    status = {t["id"]: t["status"] for t in items(data)}
    print("Milestones")
    for mid, m in data["milestones"].items():
        done = sum(1 for x in m["steps"] if status.get(x) in FINISHED)
        print(f"  {mid}  {done}/{len(m['steps'])}  {m['title']}")
    sizes = parse_complexity(args.complexity)
    shown = [t for t in data["steps"] if (args.all or t["status"] not in FINISHED)
             and (not sizes or t.get("complexity") in sizes)]
    print("\nSteps" + ("" if args.all else " (open; --all for every step)")
          + (f", complexity {', '.join(sizes)}" if sizes else ""))
    for t in shown:
        print(line_for(data, t, dec))
    active = [t for t in data["steps"] if t["status"] in ("in_progress", "blocked")]
    if active:
        print("\nAgents")
        live = running_agents()
        for t in active:
            print(f"  {t['id']:<6} {agent_line(t['id'], live)}")
    print("\nOwner checks")
    for t in data.get("checks", []):
        if args.all or t["status"] not in FINISHED:
            print(line_for(data, t, dec))
    waiting = [d["id"] for d in dec["decisions"] if d["status"] == "proposed"]
    opened = [d["id"] for d in dec["decisions"] if d["status"] == "open"]
    print(f"\nDecisions: {len(waiting)} waiting for the owner" + (f" ({', '.join(waiting)})" if waiting else "")
          + f", {len(opened)} open: {', '.join(opened)}")
    print_elsewhere()
    print("Generated: docs/plans/STATUS.md, docs/plans/DECISIONS.md, roadmap tables")


def cmd_next(args) -> None:
    data, dec = load(), load_decisions()
    sizes = parse_complexity(args.complexity)
    r = [t for t in ready(data, dec) if not sizes or (not is_check(t) and t.get("complexity") in sizes)]
    if not r:
        print("Nothing can start" + (f" with complexity {', '.join(sizes)}" if sizes else
                                     ": every open step waits on a step, a check or a decision") + ".")
    for t in r:
        who = "  ← OWNER (manual check)" if is_check(t) else f"  [{t.get('complexity') or '?'}]"
        print(f"{t['id']:<6} {plain(t['title'])[:100]}{who}")
    steps = [t for t in r if not is_check(t)]
    if steps:
        print(f"\nStart with: ./aim agent {steps[0]['id']} claude|codex|agy [--auto] [--headless]"
              f"   (or ./aim prompt {steps[0]['id']} and paste it)")
    active = [t for t in items(data) if t["status"] in ("in_progress", "review")]
    if active:
        print("\nActive:")
        live = running_agents()
        for t in active:
            print(f"  {ICON[t['status']]} {t['id']:<6} {step_state_text(t)}"
                  + (f"; {agent_line(t['id'], live)}" if t["status"] == "in_progress" else ""))
    waiting = [d for d in dec["decisions"] if d["status"] == "proposed"]
    if waiting:
        print("\nDecisions waiting for YOU:")
        for d in waiting:
            print(f"  {d['id']:<5} {plain(d.get('proposal', ''))[:100]}")
            print(f"        ./aim accept {d['id']}   |   ./aim reject {d['id']} --why \"…\"")
    print_elsewhere()
    blocked = [t for t in items(data) if t["status"] == "todo" and deps_open(data, t, dec)]
    if blocked:
        print("\nWaiting:")
        for t in blocked:
            print(f"  {t['id']:<6} ← {', '.join(deps_open(data, t, dec))}")


def cmd_show(args) -> None:
    data, dec = load(), load_decisions()
    t = item_by_id(data, args.id)
    print(f"{t['id']} — {plain(t['title'])}")
    print(f"  status: {step_state_text(t)}" + (f", since {t['since']}" if t.get("since") else ""))
    if t.get("milestone"):
        print(f"  milestone: {t['milestone']}")
    if t.get("complexity"):
        print(f"  complexity: {t['complexity']}")
    if not is_check(t) and t["status"] in ("in_progress", "blocked", "review"):
        print(f"  agent: {agent_line(t['id'])}")
    print(f"  depends on: {depends_text(t)}")
    waits = deps_open(data, t, dec)
    if waits and t["status"] == "todo":
        print(f"  waiting for: {', '.join(waits)}")
    for key, label in (("issues", "issues"), ("prs", "PRs")):
        if t.get(key):
            print(f"  {label}: " + ", ".join(f"#{n}" for n in t[key]))
    if t.get("chats"):
        print("  chats: " + ", ".join(f"chat-{n:02d}" for n in t["chats"]))
    if t.get("branch"):
        print(f"  branch: {t['branch']}" + (f" (worktree {t['worktree']})" if t.get("worktree") else ""))
    if t.get("verify"):
        print("  verify: " + " && ".join(t["verify"]))
    for did in t.get("decisions", []):
        d = decision_by_id(dec, did, required=False)
        print(f"  decision {did}: {d['status'] if d else 'MISSING'}")
    if is_check(t):
        print("\nWhat to do (owner):")
        for i, s in enumerate(t.get("steps_to_do", []), 1):
            print(f"  {i}. {s}")
        return
    section = roadmap_section(t["id"])
    print("\n" + (section if section else f"(no '### {t['id']} — …' section in the roadmap yet)"))

# ----------------------------------------------------------------- state changes


def set_status(data: dict, t: dict, status: str, agent: str | None = None) -> None:
    t["status"] = status
    if status in ("in_progress",):
        t["since"] = now()
    if agent:
        t["owner"] = agent
    if status in FINISHED:
        t["finished"] = now()
    if status == "todo":
        for k in ("owner", "since", "finished", "blocked_reason"):
            t.pop(k, None)
    if status != "blocked":
        t.pop("blocked_reason", None)


def git(*a: str, cwd: Path | None = None, check: bool = True) -> str:
    r = subprocess.run(["git", *a], cwd=cwd or ROOT, capture_output=True, text=True)
    if check and r.returncode != 0:
        sys.exit(f"git {' '.join(a)} failed:\n{r.stderr.strip()}")
    return r.stdout.strip()


def slug(text: str, words: int = 4) -> str:
    w = re.findall(r"[a-z0-9]+", plain(text).lower())
    return "-".join(w[:words]) or "work"


def cmd_claim(args) -> None:
    global ROOT
    data = load()
    t = item_by_id(data, args.id)
    if is_check(t):
        sys.exit(f"{t['id']} is an owner check: agents never claim it. The owner closes it with ./aim done {t['id']}.")
    if t["status"] in ("in_progress", "review") and t.get("owner") not in (None, args.agent) and not args.force:
        sys.exit(f"{t['id']} is {t['status']} by {t['owner']}. Use --force only after reading its handoff (./aim log).")
    if t["status"] in FINISHED and not args.force:
        sys.exit(f"{t['id']} is already {t['status']}.")
    waits = deps_open(data, t)
    if waits and not args.force:
        sys.exit(f"{t['id']} waits for {', '.join(waits)}. Stop and tell the owner (working protocol, rule 4).")
    target = ROOT
    if args.worktree:
        branch = t.get("branch") or f"feat/{t['id'].lower()}-{args.slug or slug(t['title'])}"
        cfg = config()
        main_root = main_checkout()  # worktrees are always created under the main checkout, never nested
        target = main_root / cfg["worktrees"] / t["id"].lower()
        if not target.exists():
            git("fetch", "-q", "origin", cfg["base_branch"], cwd=main_root)
            exists = subprocess.run(["git", "rev-parse", "--verify", "-q", f"refs/heads/{branch}"], cwd=main_root,
                                    capture_output=True).returncode == 0
            if exists:
                git("worktree", "add", str(target), branch, cwd=main_root)
            else:
                git("worktree", "add", "-b", branch, str(target), f"origin/{cfg['base_branch']}", cwd=main_root)
        t["branch"] = branch
        print(f"Worktree {target.relative_to(main_root)} on branch {branch}. Work there: cd {target}")
        # The claim is recorded in the worktree's copy of the plan, so it travels with the step's PR.
        ROOT = target
        _rebind_paths()
        data = load()
        t = item_by_id(data, args.id)
        t["branch"] = branch
        t["worktree"] = str(Path(cfg["worktrees"]) / t["id"].lower())
    if not t.get("current_chat") or t["status"] not in ("in_progress",):
        n = next_chat_number(data)
        t.setdefault("chats", []).append(n)
        t["current_chat"] = n
    set_status(data, t, "in_progress", args.agent)
    save(data)
    record_session(t["id"])
    print(f"{t['id']} in progress by {args.agent}; this chat is chat-{t['current_chat']:02d} "
          f"(handoff: docs/plans/handoffs/chat-{t['current_chat']:02d}.md).")
    print(f"Next: ./aim prompt {t['id']} for the full brief; before stopping: ./aim handoff {t['id']} --agent {args.agent} …")


def _rebind_paths() -> None:
    global PLANS, STEPS, DECISIONS, STATUS_MD, DECISIONS_MD, ROADMAP, HANDOFFS, GUIDE, CONFIG, PROMPTS
    PLANS = ROOT / "docs" / "plans"
    STEPS, DECISIONS = PLANS / "steps.json", PLANS / "decisions.json"
    STATUS_MD, DECISIONS_MD = PLANS / "STATUS.md", PLANS / "DECISIONS.md"
    ROADMAP, HANDOFFS, GUIDE = PLANS / "prototype-roadmap.md", PLANS / "handoffs", PLANS / "harness-guide.md"
    CONFIG, PROMPTS = ROOT / "tools" / "harness" / "config.json", ROOT / "var" / "prompts"


def handoff_problems(path: Path) -> list[str]:
    if not path.exists():
        return [f"{path.relative_to(ROOT)} does not exist (./aim handoff writes it)"]
    text = path.read_text(encoding="utf-8")
    problems = [f"missing section '{s}'" for s in HANDOFF_SECTIONS if not re.search(rf"(?m)^{re.escape(s)}", text)]
    if TODO_MARK in text:
        problems.append(f"{text.count(TODO_MARK)} '{TODO_MARK}' placeholder(s) left")
    return problems


def handoff_template(t: dict, n: int, agent: str, done: str, next_: str, problems: str, verify: str) -> str:
    base = git("rev-parse", "--short", "origin/main", check=False) or "?"
    branch = git("branch", "--show-current", check=False) or "?"
    issues = ", ".join(f"#{i}" for i in t.get("issues", [])) or "none"
    todo = f"{TODO_MARK}: fill with evidence (commands and their results)."
    return textwrap.dedent(f"""\
        # Chat {n:02d} handoff — {t['id']} {plain(t['title']).split(' — ')[0][:80]}

        Date: {today_words()}. Base: `main` at `{base}`. Agent: {agent}.
        Step: **{t['id']}** of the [prototype roadmap](../prototype-roadmap.md). Issues: {issues}.
        Branch `{branch}`.

        ## Summary

        {done or todo}

        ## Baseline verified before any change

        {todo}

        ## What was built

        {todo}

        ## Verification

        {verify or todo}

        ## Findings

        {problems or 'None.'}

        ## Open decisions

        {TODO_MARK}: decisions proposed with ./aim propose, or "None".

        ## Next step

        {next_ or todo}
        """)


def cmd_handoff(args) -> None:
    data = load()
    t = item_by_id(data, args.id)
    if is_check(t):
        sys.exit("Owner checks have no handoff.")
    n = t.get("current_chat")
    if not n:
        sys.exit(f"{t['id']} has no current chat. Run ./aim claim {t['id']} --agent {args.agent} first.")
    path = handoff_path(n)
    if not path.exists():
        HANDOFFS.mkdir(parents=True, exist_ok=True)
        path.write_text(handoff_template(t, n, args.agent, args.done, args.next, args.problems or "", args.verify or ""),
                        encoding="utf-8")
        print(f"Wrote {path.relative_to(ROOT)}. Replace every {TODO_MARK} with evidence before ./aim review.")
    else:
        note = [f"\n## Update {now()} ({args.agent})", "", f"- Done: {args.done}", f"- Next: {args.next}"]
        if args.verify:
            note.append(f"- Verified: {args.verify}")
        if args.problems:
            note.append(f"- Problems: {args.problems}")
        with path.open("a", encoding="utf-8") as f:
            f.write("\n".join(note) + "\n")
        print(f"Appended an update to {path.relative_to(ROOT)}.")
    if args.status:
        set_status(data, t, args.status, args.agent)
    save(data)
    problems = handoff_problems(path)
    if problems:
        print("Still to complete: " + "; ".join(problems))


def cmd_review(args) -> None:
    data = load()
    t = item_by_id(data, args.id)
    if args.pr:
        if args.pr not in t.setdefault("prs", []):
            t["prs"].append(args.pr)
    if not t.get("prs"):
        sys.exit("A step goes to review with its PR: ./aim review <step> --pr <number>.")
    if t.get("current_chat") and not args.force:
        problems = handoff_problems(handoff_path(t["current_chat"]))
        if problems:
            sys.exit("The handoff is not complete: " + "; ".join(problems))
    set_status(data, t, "review", args.agent)
    save(data)
    print(f"{t['id']} in review: PR #{t['prs'][-1]}. Commit docs/plans and the handoff with the PR.")


def cmd_done(args) -> None:
    data = load()
    t = item_by_id(data, args.id)
    if is_check(t):
        owner_only(args, f"Close owner check {t['id']}")
    elif t.get("current_chat") and not args.force:
        problems = handoff_problems(handoff_path(t["current_chat"]))
        if problems:
            sys.exit("The handoff is not complete: " + "; ".join(problems) + " (--force to override).")
    set_status(data, t, "done", args.agent)
    t.pop("current_chat", None)
    save(data)
    print(f"{t['id']} done.")
    newly = [x["id"] for x in ready(data, load_decisions())]
    if newly:
        print("Ready now: " + ", ".join(newly))


def cmd_simple(args) -> None:
    data = load()
    t = item_by_id(data, args.id)
    target = {"skip": "skipped", "reset": "todo"}[args.cmd]
    if args.cmd == "skip":
        owner_only(args, f"Skip {t['id']}")
    set_status(data, t, target, args.agent)
    if target == "todo":
        t.pop("current_chat", None)
    save(data)
    print(f"{t['id']} → {target}")


def cmd_block(args) -> None:
    data = load()
    t = item_by_id(data, args.id)
    set_status(data, t, "blocked", args.agent)
    t["blocked_reason"] = args.reason
    save(data)
    print(f"{t['id']} blocked: {args.reason}. Tell the owner in chat; record a decision with ./aim propose if one is needed.")

# ----------------------------------------------------------------- decisions


def next_decision_id(dec: dict) -> str:
    """The next free `D<n>`, counting the decisions of this checkout and of every other worktree.

    A decision proposed in another worktree lives on its branch until its PR is merged; without this a proposal
    made in parallel from the same `main` would take the same id.
    """
    ids = [d["id"] for d in dec["decisions"]]
    for wt in worktree_list():
        if wt.get("prunable") or wt["path"].resolve() == ROOT.resolve():
            continue
        try:
            ids += [d.get("id", "") for d in read_json(wt["path"] / "docs" / "plans" / "decisions.json")["decisions"]]
        except (OSError, ValueError, KeyError, TypeError):
            continue
    nums = [int(m.group(1)) for i in ids if (m := re.fullmatch(r"D(\d+)", i))]
    return f"D{max(nums, default=0) + 1}"


def cmd_decisions(args) -> None:
    dec = load_decisions()
    shown = [d for d in dec["decisions"] if args.all or d["status"] in ("open", "proposed")]
    for state in DECISION_STATES:
        rows = [d for d in shown if d["status"] == state]
        if not rows:
            continue
        print(f"\n{state.upper()}")
        for d in rows:
            text = d.get("proposal") if state == "proposed" else d.get("decision") or d.get("question") or ""
            blocks = f"  [blocks: {d['blocks']}]" if d.get("blocks") and state in ("open", "proposed") else ""
            print(f"  {d['id']:<8} {plain(text)[:110]}{blocks}")
    if not args.all:
        print("\n(--all for accepted and rejected decisions)")


def cmd_propose(args) -> None:
    dec = load_decisions()
    if args.id:
        d = decision_by_id(dec, args.id)
        if d["status"] == "accepted" and not args.revise:
            sys.exit(f"{d['id']} is accepted. To propose a change, add --revise.")
    else:
        d = {"id": next_decision_id(dec), "question": args.question or ""}
        dec["decisions"].append(d)
    if args.question:
        d["question"] = args.question
    d["status"] = "proposed"
    d["proposal"] = args.text
    d["why"] = args.why
    d["proposed_by"] = args.agent or "?"
    d["proposed_on"] = now()
    if args.blocks:
        d["blocks"] = args.blocks
    save(decisions=dec)
    sync_brief_status(d)
    print(f"{d['id']} proposed. The owner answers with ./aim accept {d['id']} or ./aim reject {d['id']} --why \"…\".")
    print("Do not implement it before it is accepted (working protocol, rule 4).")


def cmd_accept(args) -> None:
    dec = load_decisions()
    d = decision_by_id(dec, args.id)
    owner_only(args, f"Accept {d['id']}")
    if d.get("decision") and d["status"] == "accepted":
        d.setdefault("history", []).append(f"{d.get('date', '?')}: {d['decision']}")
    d["decision"] = args.text or d.get("proposal") or d.get("question")
    d["status"] = "accepted"
    d["date"] = today_words()
    d.pop("proposal", None)
    save(decisions=dec)
    sync_brief_status(d)
    print(f"{d['id']} accepted: {d['decision']}")
    data = load()
    unblocked = [t["id"] for t in ready(data, dec) if d["id"] in t.get("decisions", [])]
    if unblocked:
        print("Ready now: " + ", ".join(unblocked))


def cmd_reject(args) -> None:
    dec = load_decisions()
    d = decision_by_id(dec, args.id)
    owner_only(args, f"Reject the proposal for {d['id']}")
    d.setdefault("history", []).append(f"{today_words()}: rejected proposal: {d.get('proposal', '')} ({args.why})")
    d.pop("proposal", None)
    d["status"] = "open" if d.get("question") else "rejected"
    d["why"] = args.why
    save(decisions=dec)
    sync_brief_status(d)
    print(f"{d['id']} → {d['status']} ({args.why})")


def sync_brief_status(d: dict) -> None:
    """Keep the `Status: … · Investigation: … · Blocks: …` line of a decision's brief in step with decisions.json."""
    path = ROOT / d["brief"] if d.get("brief") else None
    if not path or not path.exists():
        return
    lines = path.read_text(encoding="utf-8").split("\n")
    for i, line in enumerate(lines):
        if line.startswith("Status: "):
            parts = line.split(" · ")
            parts[0] = f"Status: {d['status']}"
            if d.get("blocks"):
                parts = [f"Blocks: {d['blocks']}" if p.startswith("Blocks: ") else p for p in parts]
            if lines[i] != " · ".join(parts):
                lines[i] = " · ".join(parts)
                path.write_text("\n".join(lines), encoding="utf-8")
            return

# ----------------------------------------------------------------- prompt


def main_checkout() -> Path:
    """The main checkout of the repository, also when the harness runs in a worktree."""
    common = git("rev-parse", "--path-format=absolute", "--git-common-dir", check=False)
    return Path(common).parent if common else ROOT


def file_block(rel: str) -> str:
    p = ROOT / rel
    if not p.exists():
        return f"(missing: {rel})"
    return f"<file path=\"{rel}\">\n{p.read_text(encoding='utf-8').rstrip()}\n</file>"


def cmd_prompt(args) -> None:
    data, dec = load(), load_decisions()
    t = item_by_id(data, args.id)
    if is_check(t):
        sys.exit(f"{t['id']} is an owner check: there is no agent prompt. ./aim show {t['id']} lists what to do.")
    cfg = config()
    agent = args.agent or {"claude": "claude", "codex": "codex", "chatgpt": "chatgpt"}.get(args.tool, "agent")
    resuming = t["status"] == "in_progress" and t.get("current_chat")
    main_root = main_checkout()
    workdir = main_root / t["worktree"] if t.get("worktree") else main_root
    previous = [p for n, p in handoff_files() if n in t.get("chats", [])] or [p for _, p in handoff_files()[-1:]]
    reading = ["AGENTS.md", "docs/plans/prototype-roadmap.md (sections \"Working protocol\" and " + t["id"] + ")",
               "docs/plans/harness-guide.md (section \"For agents\")"]
    reading += [str(p.relative_to(ROOT)) for p in previous[-2:]]
    decisions = [decision_by_id(dec, did, required=False) for did in t.get("decisions", [])]
    lines = [f"# AIM-PRO step {t['id']}: {plain(t['title'])}", ""]
    lines += [f"Work in {workdir} (GitHub: {cfg['github']}). Chat in Italian with the owner; write code, docs and "
              "GitHub content in English." + (" Do not spawn agents." if args.tool in ("claude", "codex") else ""), ""]
    lines += ["## Start", "",
              "```bash",
              "./aim status && ./aim log -n 3",
              f"./aim show {t['id']}",
              f"./aim claim {t['id']} --agent {agent}" + ("" if t.get("worktree") else " --worktree"),
              f"cd {main_root / config()['worktrees'] / t['id'].lower()}   # then work only there",
              "./aim check baseline     # the baseline of the working protocol, before any change",
              "```", ""]
    if resuming:
        lines += [f"This step is already in progress (owner {t.get('owner')}, since {t.get('since')}). Continue it: "
                  f"read docs/plans/handoffs/chat-{t['current_chat']:02d}.md if it exists and the branch "
                  f"`{t.get('branch', '?')}`; do not redo finished work.", ""]
    lines += ["## Read first", ""] + [f"- {r}" for r in reading] + [""]
    if t.get("brief"):
        lines += [f"## The investigation (brief {t['brief']})", "",
                  f"Fill its Findings and Recommendation with evidence, then ./aim propose {t.get('decision')} \"…\" "
                  "--why \"…\". Do not implement the choice: the owner accepts it first.", "", file_block(t["brief"]), ""]
    else:
        lines += ["## The step (from the roadmap)", "", roadmap_section(t["id"]) or "(no section: stop and ask the owner)", ""]
    protocol = roadmap_part("Working protocol for every chat").split("\n", 1)[-1].strip()
    lines += ["## The working protocol (from the roadmap)", "", protocol, ""]
    if decisions:
        lines += ["## Decisions this step depends on", ""]
        for did, d in zip(t.get("decisions", []), decisions):
            if d is None:
                lines.append(f"- {did}: MISSING from docs/plans/decisions.json — stop and tell the owner.")
            else:
                lines.append(f"- {did} ({d['status']}): {d.get('decision') or d.get('proposal') or d.get('question')}")
        lines.append("")
    lines += ["## Rules", "",
              "- Follow the working protocol of the roadmap exactly; the harness commands below replace its manual bookkeeping.",
              "- Never decide for the owner: an open choice is `./aim propose …` and a question in chat; then stop.",
              "- No model calls or live runs without explicit owner authorization; synthetic data only.",
              "- Never edit docs/plans/STATUS.md, DECISIONS.md or the generated roadmap blocks by hand; never run "
              "./aim accept, ./aim reject, ./aim skip or close an owner check C….",
              "- Commit small and often; never leave uncommitted work at a handoff.", ""]
    lines += ["## Finish (or stop for any reason)", "",
              "```bash",
              f"./aim handoff {t['id']} --agent {agent} --done \"…\" --next \"…\" [--verify \"…\"] [--problems \"…\"]",
              "# then replace every TODO(aim) of the handoff with evidence, publish the PR and:",
              f"./aim review {t['id']} --pr <number> --agent {agent}",
              "```", "",
              "Commit docs/plans (steps.json, the generated files, the handoff) in the step's PR.", ""]
    if args.inline or args.tool == "chatgpt":
        lines += ["## Shared files", "", file_block("AGENTS.md"), ""]
        for p in previous[-1:]:
            lines += [file_block(str(p.relative_to(ROOT))), ""]
    text = "\n".join(lines)
    PROMPTS.mkdir(parents=True, exist_ok=True)
    out = PROMPTS / f"{t['id']}-{args.tool}.md"
    out.write_text(text + "\n", encoding="utf-8")
    if getattr(args, "quiet", False):
        return
    print(text)
    print(f"\n(saved to {out.relative_to(ROOT)})", file=sys.stderr)

# ----------------------------------------------------------------- checks


def expand(group: str, cfg: dict, seen: set | None = None) -> list[dict]:
    seen = seen or set()
    if group in seen:
        sys.exit(f"Check group {group} includes itself.")
    seen.add(group)
    out = []
    for c in cfg["checks"].get(group, []):
        out += expand(c[1:], cfg, seen) if isinstance(c, str) else [c]
    return out


def http_ok(url: str, timeout: float = 4.0) -> tuple[bool, str]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return 200 <= r.status < 400, str(r.status)
    except urllib.error.HTTPError as e:
        return False, str(e.code)
    except Exception as e:  # noqa: BLE001 - any failure means "not up"
        return False, type(e).__name__


def project_python() -> str:
    """AIM_PYTHON, else the project's .venv (this checkout's or the main checkout's), else this interpreter."""
    if os.environ.get("AIM_PYTHON"):
        return os.environ["AIM_PYTHON"]
    for base in (ROOT, main_checkout()):
        candidate = base / ".venv" / "bin" / "python"
        if candidate.exists():
            return str(candidate)
    return sys.executable


def run_checks(checks: list[dict], cfg: dict) -> bool:
    env = {**os.environ, **cfg.get("env", {})}
    python = project_python()
    ok_all = True
    for c in checks:
        cwd = ROOT / c.get("cwd", ".")
        if "url" in c:
            ok, info = http_ok(c["url"])
        elif (cwd / "package.json").exists() and not (cwd / "node_modules").exists():
            ok, info = False, f"not run: no node_modules in {cwd.relative_to(ROOT)}; run: cd {cwd} && npm ci --ignore-scripts"
        else:
            cmd = c["cmd"].replace("{python}", shlex.quote(python))
            start = dt.datetime.now()
            r = subprocess.run(cmd, shell=True, cwd=cwd, env=env, capture_output=True, text=True)
            secs = (dt.datetime.now() - start).total_seconds()
            ok, info = r.returncode == 0, f"exit {r.returncode}, {secs:.0f} s"
            if not ok:
                tail = (r.stdout + r.stderr).strip().splitlines()[-15:]
                info += "\n      " + "\n      ".join(tail)
        ok_all &= ok
        print(f"  {'✓' if ok else '✗'} {c['name']}  ({info})", flush=True)
    return ok_all


def cmd_check(args) -> None:
    cfg = config()
    target = args.target
    print(f"python: {project_python()}")
    if target in cfg["checks"]:
        print(f"{target}:")
        sys.exit(0 if run_checks(expand(target, cfg), cfg) else 1)
    data = load()
    if target.upper() in data["milestones"]:
        m = data["milestones"][target.upper()]
        status = {t["id"]: t["status"] for t in items(data)}
        open_ = [x for x in m["steps"] if status.get(x) not in FINISHED]
        print(f"{target.upper()} — {m['title']}")
        print(f"  steps and checks: {len(m['steps']) - len(open_)}/{len(m['steps'])} finished" +
              (f"; open: {', '.join(open_)}" if open_ else ""))
        ok = not open_
        for group in m.get("checks", []):
            print(f"{group}:")
            ok &= run_checks(expand(group, cfg), cfg)
        print("REACHED" if ok else "NOT REACHED")
        sys.exit(0 if ok else 1)
    t = item_by_id(data, target)
    checks = [{"name": v, "cmd": v} for v in t.get("verify", [])] or expand("baseline:quick", cfg)
    print(f"{t['id']} verify:")
    sys.exit(0 if run_checks(checks, cfg) else 1)

# ----------------------------------------------------------------- log, render, selfcheck


def section_text(text: str, heading: str) -> str:
    m = re.search(rf"(?ms)^## {re.escape(heading)}[^\n]*\n(.*?)(?=^## |\Z)", text)
    return m.group(1).strip() if m else ""


def cmd_log(args) -> None:
    for num, p, first in latest_handoffs(args.n):
        text = p.read_text(encoding="utf-8")
        nxt = section_text(text, "Next step") or section_text(text, "Next")
        print(f"chat-{num:02d}  {first}")
        if nxt:
            print(textwrap.indent(textwrap.shorten(nxt, 400, placeholder=" …"), "    next: "))
        print()


def cmd_render(args) -> None:
    if args.check:
        stale = [str(p.relative_to(ROOT)) for p, text in rendered().items()
                 if not p.exists() or p.read_text(encoding="utf-8") != text]
        if stale:
            sys.exit("Out of date (run ./aim render): " + ", ".join(stale))
        print("Generated files are up to date.")
        return
    render()
    print("Rendered docs/plans/STATUS.md, docs/plans/DECISIONS.md and the roadmap blocks.")


def validate(data: dict, dec: dict) -> list[str]:
    problems = []
    ids = [t["id"] for t in items(data)]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        problems.append(f"duplicate step/check ids: {sorted(dup)}")
    dids = [d["id"] for d in dec["decisions"]]
    ddup = {i for i in dids if dids.count(i) > 1}
    if ddup:
        problems.append(f"duplicate decision ids: {sorted(ddup)}")
    for t in items(data):
        if t["status"] not in STATES:
            problems.append(f"{t['id']}: unknown status {t['status']}")
        for d in t.get("depends_on", []):
            if d not in ids:
                problems.append(f"{t['id']}: depends on unknown {d}")
        for d in t.get("decisions", []):
            if d not in dids:
                problems.append(f"{t['id']}: needs unknown decision {d}")
        if t.get("brief") and not (ROOT / t["brief"]).exists():
            problems.append(f"{t['id']}: brief {t['brief']} is missing")
        if (not is_check(t) and not t.get("brief") and t["status"] not in ("todo", "skipped")
                and not roadmap_section(t["id"])):
            problems.append(f"{t['id']}: no '### {t['id']} — …' section in the roadmap")
        if t.get("milestone") and t["milestone"] not in data["milestones"]:
            problems.append(f"{t['id']}: unknown milestone {t['milestone']}")
        if t.get("complexity") and t["complexity"] not in COMPLEXITIES:
            problems.append(f"{t['id']}: complexity {t['complexity']} is not one of {', '.join(COMPLEXITIES)}")
    for mid, m in data["milestones"].items():
        for x in m["steps"]:
            if x not in ids:
                problems.append(f"{mid}: unknown step {x}")
    for d in dec["decisions"]:
        if d["status"] not in DECISION_STATES:
            problems.append(f"{d['id']}: unknown status {d['status']}")
        if d["status"] == "proposed" and not d.get("proposal"):
            problems.append(f"{d['id']}: proposed without a proposal")
        if d["status"] == "open" and not d.get("question"):
            problems.append(f"{d['id']}: open without a question")
        if d["status"] == "accepted" and not d.get("decision"):
            problems.append(f"{d['id']}: accepted without the decision text")
    text = ROADMAP.read_text(encoding="utf-8")
    for block in ("steps", "decisions"):
        if f"<!-- aim:{block} start" not in text:
            problems.append(f"roadmap: missing the generated block aim:{block}")
    return problems


def routing_problems(cfg: dict) -> list[str]:
    problems = []
    for size, route in cfg.get("routing", {}).items():
        if size not in COMPLEXITIES:
            problems.append(f"config.json routing: {size} is not one of {', '.join(COMPLEXITIES)}")
        if not isinstance(route, dict) or route.get("runner", "claude") not in RUNNERS:
            problems.append(f"config.json routing {size}: the runner is claude, codex or agy")
        elif not isinstance(route.get("args", []), list):
            problems.append(f"config.json routing {size}: args is a list")
    return problems


def cmd_selfcheck(args) -> None:
    problems = validate(load(), load_decisions())
    guide = GUIDE.read_text(encoding="utf-8") if GUIDE.exists() else ""
    for cmd in COMMANDS:
        if f"./aim {cmd}" not in guide:
            problems.append(f"harness-guide.md does not document ./aim {cmd}")
    problems += routing_problems(config())
    stale = [str(p.relative_to(ROOT)) for p, t in rendered().items() if not p.exists() or p.read_text(encoding="utf-8") != t]
    if stale:
        problems.append("generated files out of date (./aim render): " + ", ".join(stale))
    if problems:
        print("\n".join(f"✗ {p}" for p in problems))
        sys.exit(1)
    print(f"selfcheck OK: {len(load()['steps'])} steps, {len(load_decisions()['decisions'])} decisions, "
          f"{len(COMMANDS)} commands documented, generated files up to date.")

# ----------------------------------------------------------------- worktrees and GitHub


def worktree_list() -> list[dict]:
    """Every worktree of the repository: path, branch, and the plan it holds (claims live on step branches)."""
    out = git("worktree", "list", "--porcelain", check=False)
    trees, cur = [], {}
    for line in out.splitlines() + [""]:
        if not line.strip():
            if cur:
                trees.append(cur)
            cur = {}
        elif line.startswith("worktree "):
            cur["path"] = Path(line[9:])
        elif line.startswith("branch "):
            cur["branch"] = line[7:].removeprefix("refs/heads/")
        elif line.startswith("detached"):
            cur["branch"] = "(detached)"
        elif line.startswith("prunable"):
            cur["prunable"] = True
    return trees


def plan_at(path: Path) -> tuple[dict | None, dict | None]:
    try:
        return (read_json(path / "docs" / "plans" / "steps.json"), read_json(path / "docs" / "plans" / "decisions.json"))
    except (OSError, ValueError):
        return None, None


def elsewhere() -> list[dict]:
    """Claims and proposals recorded in other worktrees that this checkout does not have yet.

    A step finished here or a decision already decided here is not listed: the other worktree holds an older copy.
    """
    here = {t["id"]: t for t in items(load())}
    here_dec = {d["id"]: d for d in load_decisions()["decisions"]}
    found = []
    for wt in worktree_list():
        if wt.get("prunable") or wt["path"].resolve() == ROOT.resolve():
            continue
        data, dec = plan_at(wt["path"])
        if not data:
            continue
        for t in items(data):
            mine = here.get(t["id"])
            if (t["status"] in ("in_progress", "review", "blocked")
                    and (not mine or (mine["status"] != t["status"] and mine["status"] not in FINISHED))):
                found.append({"kind": "step", "item": t, "worktree": wt})
        for d in (dec or {}).get("decisions", []):
            mine = here_dec.get(d["id"])
            if d["status"] == "proposed" and (not mine or mine["status"] not in DECIDED | {"proposed"}):
                found.append({"kind": "decision", "item": d, "worktree": wt})
    return found


def rel(path: Path) -> str:
    try:
        return str(path.relative_to(main_checkout()))
    except ValueError:
        return str(path)


def print_elsewhere() -> None:
    rows = elsewhere()
    if not rows:
        return
    print("\nIn other worktrees (not on this branch yet):")
    for r in rows:
        x, wt = r["item"], r["worktree"]
        if r["kind"] == "step":
            print(f"  {ICON[x['status']]} {x['id']:<6} {step_state_text(x)}  [{rel(wt['path'])}, {wt.get('branch')}]")
        else:
            print(f"  ? {x['id']:<6} proposed: {plain(x.get('proposal', ''))[:80]}  [{rel(wt['path'])}]")


def cmd_worktrees(args) -> None:
    cfg = config()
    if args.fetch:
        git("fetch", "-q", "origin", cfg["base_branch"], check=False)
    base = f"origin/{cfg['base_branch']}"
    for wt in worktree_list():
        p = wt["path"]
        if wt.get("prunable"):
            print(f"{rel(p)}\n    prunable (folder gone): git worktree prune")
            continue
        counts = git("rev-list", "--left-right", "--count", f"{base}...HEAD", cwd=p, check=False).split()
        behind, ahead = (counts + ["?", "?"])[:2]
        dirty = len([l for l in git("status", "--porcelain", cwd=p, check=False).splitlines() if l.strip()])
        data, _ = plan_at(p)
        claims = [f"{t['id']} {t['status']}" for t in items(data or {"steps": []}) if t["status"] in ("in_progress", "review", "blocked")]
        print(f"{rel(p)}  [{wt.get('branch')}]")
        print(f"    {ahead} ahead, {behind} behind {base}; {dirty} uncommitted change(s); last change {ago(latest_change(p))}"
              + (f"; plan: {', '.join(claims)}" if claims else ""))


def gh_json(*a: str):
    r = subprocess.run(["gh", *a, "--repo", config()["github"]], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "gh failed")
    return json.loads(r.stdout or "null")


def ci_state(rollup: list[dict] | None) -> str:
    states = [(c.get("conclusion") or c.get("state") or c.get("status") or "").upper() for c in rollup or []]
    if not states:
        return "no checks"
    if any(s in ("FAILURE", "ERROR", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED") for s in states):
        return "CI failing"
    if any(s in ("PENDING", "QUEUED", "IN_PROGRESS", "EXPECTED", "WAITING", "") for s in states):
        return "CI running"
    return "CI green"


def cmd_issues(args) -> None:
    data = load()
    try:
        prs = gh_json("pr", "list", "--state", "all", "--limit", "200",
                      "--json", "number,state,title,headRefName,statusCheckRollup")
        issues = gh_json("issue", "list", "--state", "all", "--limit", "300", "--json", "number,state,title")
    except (RuntimeError, FileNotFoundError) as e:
        sys.exit(f"gh is not available or not signed in: {e}")
    pr_by = {p["number"]: p for p in prs}
    issue_by = {i["number"]: i for i in issues}
    linked = set()
    changed = False
    for t in data["steps"]:
        nums = t.get("prs", []) + t.get("issues", [])
        linked.update(nums)
        if t["status"] in FINISHED and not args.all:
            continue
        parts = []
        for n in t.get("issues", []):
            i = issue_by.get(n)
            parts.append(f"issue #{n} {i['state'].lower() if i else '?'}")
        for n in t.get("prs", []):
            p = pr_by.get(n)
            parts.append(f"PR #{n} {p['state'].lower() if p else '?'}" + (f" ({ci_state(p['statusCheckRollup'])})" if p and p["state"] == "OPEN" else ""))
        print(f"{ICON[t['status']]} {t['id']:<6} " + ("; ".join(parts) or "no issue or PR"))
        last = pr_by.get(t["prs"][-1]) if t.get("prs") else None
        if t["status"] == "review" and last and last["state"] == "MERGED":
            if args.sync:
                set_status(data, t, "done")
                t.pop("current_chat", None)
                changed = True
                print(f"    PR #{last['number']} merged → {t['id']} done")
            else:
                print(f"    PR #{last['number']} is merged: ./aim done {t['id']} (or ./aim issues --sync)")
    open_unlinked = [p for p in prs if p["state"] == "OPEN" and p["number"] not in linked]
    if open_unlinked:
        print("\nOpen PRs not linked to a step:")
        for p in open_unlinked:
            print(f"  #{p['number']} {p['title'][:80]} [{p['headRefName']}] ({ci_state(p['statusCheckRollup'])})")
    if changed:
        save(data)

# ----------------------------------------------------------------- investigations


def cmd_investigate(args) -> None:
    data, dec = load(), load_decisions()
    did = next_decision_id(dec)
    n = 1 + max([int(t["id"][1:]) for t in data["steps"] if re.fullmatch(r"I\d+", t["id"])], default=0)
    iid = f"I{n}"
    blocks = [b.strip() for b in (args.blocks or "").split(",") if b.strip()]
    for b in blocks:
        item_by_id(data, b)
    brief_rel = f"docs/plans/investigations/{did}.md"
    options = "\n".join(f"- {o.strip()}" for o in (args.options or "").split(";") if o.strip()) \
        or "- (to be identified by the investigation)"
    criteria = "\n".join(f"- {c.strip()}" for c in (args.criteria or "").split(";") if c.strip())
    brief = textwrap.dedent(f"""\
        # {did}: {args.question}

        Status: open · Investigation: {iid} · Blocks: {', '.join(blocks) or 'nothing'}

        ## Question

        {args.question}

        ## Context

        {args.context or '(see the roadmap sections of the blocked steps and the decisions they cite)'}

        ## Options to compare

        {{options}}

        ## Criteria

        - Consistent with the accepted decisions (DECISIONS.md) and the roadmap's direction (ALM is the reference model)
        - Keeps every generated artefact a proposal that a person decides and applies
        - Testable offline with synthetic data
        - Smallest change that serves the blocked steps
        {{criteria}}

        ## Findings

        {TODO_MARK}: what was checked (code, docs, tests, throwaway experiments) and what was found, with file paths
        and commands. No model call or live run without the owner's explicit authorization.

        ## Recommendation

        {TODO_MARK}: the option recommended, why, and its consequences for the blocked steps. Then
        `./aim propose {did} "…" --why "…"`. Do not implement it: the owner accepts it first.
        """).replace("{options}", options).replace("{criteria}", criteria)
    (ROOT / brief_rel).parent.mkdir(parents=True, exist_ok=True)
    (ROOT / brief_rel).write_text(brief.replace("\n\n\n", "\n\n"), encoding="utf-8")
    dec["decisions"].append({"id": did, "status": "open", "question": args.question,
                             "blocks": ", ".join(blocks) or "nothing yet", "brief": brief_rel})
    data["steps"].append({"id": iid, "phase": "—", "milestone": None, "title": f"Investigate {did}: {args.question}",
                          "depends_on": [], "decisions": [], "issues": [], "prs": [], "chats": [],
                          "brief": brief_rel, "decision": did, "status": "todo"})
    for t in items(data):
        if t["id"] in blocks and did not in t.setdefault("decisions", []):
            t["decisions"].append(did)
    save(data, dec)
    print(f"{did} opened; investigation {iid} created; brief {brief_rel}.")
    if blocks:
        print(f"{', '.join(blocks)} now wait for {did} to be accepted.")
    print(f"Start it: ./aim agent {iid} claude|codex|agy   (then you answer with ./aim accept {did})")


def id_list(value: str | None) -> list[str]:
    return [x.strip() for x in (value or "").split(",") if x.strip()]


def cmd_add(args) -> None:
    """Add a step (S…), an owner check (C…) or a milestone (M…) to steps.json, in a PR the owner merges."""
    data, dec = load(), load_decisions()
    new_id = args.id
    kind = {"S": "step", "C": "check", "M": "milestone"}.get(new_id[:1])
    if not kind or not re.fullmatch(r"[SCM]\d+[a-z]?\d*", new_id):
        sys.exit(f"{new_id}: the id is S<n>, C<n> or M<n> (a suffix such as S17b is allowed). "
                 "Investigations come from ./aim investigate.")
    if new_id in [t["id"] for t in items(data)] or new_id in data["milestones"]:
        sys.exit(f"{new_id} already exists. Run ./aim show {new_id}.")
    known = {t["id"] for t in items(data)}
    depends, decisions = id_list(args.depends), id_list(args.decisions)
    for d in depends:
        if d not in known:
            sys.exit(f"{new_id}: depends on unknown {d}. Add {d} first.")
    for d in decisions:
        decision_by_id(dec, d)
    if args.milestone and args.milestone not in data["milestones"]:
        sys.exit(f"{new_id}: unknown milestone {args.milestone}. Add it first: ./aim add {args.milestone} \"title\".")
    if args.complexity and args.complexity not in COMPLEXITIES:
        sys.exit(f"{new_id}: complexity {args.complexity} is not one of {', '.join(COMPLEXITIES)}.")
    misplaced = [flag for flag, value, allowed in (
        ("--todo", args.todo, {"check"}), ("--steps", args.steps, {"milestone"}),
        ("--decisions", args.decisions, {"step"}), ("--complexity", args.complexity, {"step"}),
        ("--phase", args.phase, {"step"}), ("--depends-note", args.depends_note, {"step"}),
        ("--after", args.after, {"step", "check"}), ("--depends", args.depends, {"step", "check"}),
        ("--milestone", args.milestone, {"step", "check"})) if value and kind not in allowed]
    if misplaced:
        sys.exit(f"{new_id} is a {kind}: {', '.join(misplaced)} do not apply.")

    if kind == "milestone":
        members = id_list(args.steps)
        for x in members:
            if x not in known:
                sys.exit(f"{new_id}: unknown step or check {x}.")
            t = item_by_id(data, x)
            other = t.get("milestone") or next((m for m, v in data["milestones"].items() if x in v["steps"]), None)
            if other:
                sys.exit(f"{x} already belongs to {other}.")
        data["milestones"][new_id] = {"title": args.title, "steps": members, "checks": []}
        for t in items(data):
            if t["id"] in members and not is_check(t):
                t["milestone"] = new_id
        save(data)
        print(f"Milestone {new_id} added" + (f" with {', '.join(members)}." if members else "."))
        return

    if kind == "check":
        todo = [x.strip() for x in (args.todo or "").split(";") if x.strip()]
        if not todo:
            sys.exit(f'{new_id}: an owner check needs --todo "what the owner does; …; ./aim done {new_id}".')
        entry = {"id": new_id, "title": args.title, "depends_on": depends, "steps_to_do": todo, "status": "todo"}
        group = data.setdefault("checks", [])
    else:
        entry = {"id": new_id, "phase": args.phase or "—", "milestone": args.milestone, "title": args.title,
                 "depends_on": depends}
        if args.depends_note:
            entry["depends_note"] = args.depends_note
        entry.update({"decisions": decisions, "issues": [], "prs": [], "chats": []})
        if args.complexity:
            entry["complexity"] = args.complexity
        entry["status"] = "todo"
        group = data["steps"]
    if args.after:
        pos = next((i for i, t in enumerate(group) if t["id"] == args.after), None)
        if pos is None:
            sys.exit(f"{new_id}: --after {args.after} is not a {kind} of steps.json.")
        group.insert(pos + 1, entry)
    elif kind == "step":
        last = max((i for i, t in enumerate(group) if t["id"].startswith("S")), default=len(group) - 1)
        group.insert(last + 1, entry)  # before the investigations
    else:
        group.append(entry)
    if args.milestone:
        data["milestones"][args.milestone]["steps"].append(new_id)
    save(data)
    waits = depends + decisions
    print(f"{new_id} added ({kind}" + (f", {args.milestone}" if args.milestone else "") + ")"
          + (f", waits for {', '.join(waits)}." if waits else "."))
    if kind == "step" and not roadmap_section(new_id):
        print(f"Write its guidance in the roadmap: a section '### {new_id} — {args.title}' (Goal, Scope, Acceptance).")

# ----------------------------------------------------------------- agents: runners, agent, sessions, pr

RUNNERS = ["claude", "codex", "agy"]
AGENT_DEFAULTS = {
    "default_runner": "claude",
    "claude": {"model": None, "headless_args": ["--permission-mode", "auto"],
               "auto_args": ["--permission-mode", "bypassPermissions"]},
    "codex": {"model": None, "sandbox_writable_roots": [".git"], "network_access": True, "headless_args": [],
              "auto_args": ["-a", "never"]},
    "agy": {"model": None, "headless_args": ["--mode", "auto"], "auto_args": ["--dangerously-skip-permissions"]},
}
COMPLEXITIES = ["XS", "S", "M", "M-L", "L"]
CLAUDE_NESTED_ENV_VARS = ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT")
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "0.0.0.0"}
LOCAL_CODEX_PROVIDERS = {"oss", "ollama", "lmstudio"}


def parse_complexity(spec: str | None) -> list[str] | None:
    """'xs,s' or 'm-l' or 'ml' → ['XS', 'S'] / ['M-L']; None when no filter."""
    if not spec:
        return None
    aliases = {c.lower(): c for c in COMPLEXITIES} | {c.lower().replace("-", ""): c for c in COMPLEXITIES}
    codes = []
    for part in spec.split(","):
        token = part.strip().lower()
        if not token:
            continue
        if token not in aliases:
            sys.exit(f"unknown complexity '{part.strip()}' (choose from: {', '.join(COMPLEXITIES)})")
        if aliases[token] not in codes:
            codes.append(aliases[token])
    return codes or None


def agent_config() -> dict:
    cfg = config().get("agents", {})
    out = json.loads(json.dumps(AGENT_DEFAULTS))
    out["default_runner"] = cfg.get("default_runner", out["default_runner"])
    for runner in RUNNERS:
        out[runner].update(cfg.get(runner, {}))
    return out


def git_common_dir() -> str:
    return git("rev-parse", "--path-format=absolute", "--git-common-dir", check=False) or str(ROOT / ".git")


def probe_runner(runner: str, path_env: str | None = None) -> dict:
    """Whether `runner` is on PATH, also when a sandbox blocks the target of its symlink."""
    import shutil
    import stat
    path_env = os.environ.get("PATH", "") if path_env is None else path_env
    found = shutil.which(runner, path=path_env)
    if found:
        return {"runner": runner, "installed": True, "status": "ready", "path": found, "target": None}
    for entry in filter(None, path_env.split(os.pathsep)):
        candidate = os.path.join(os.path.expanduser(entry), runner)
        try:
            lst = os.lstat(candidate)
        except OSError:
            continue
        target = os.readlink(candidate) if stat.S_ISLNK(lst.st_mode) else None
        try:
            st = os.stat(candidate)
        except FileNotFoundError:
            continue
        except PermissionError:
            return {"runner": runner, "installed": True, "status": "sandbox-blocked", "path": candidate, "target": target}
        if stat.S_ISREG(st.st_mode) and st.st_mode & 0o111:
            return {"runner": runner, "installed": True, "status": "sandbox-blocked", "path": candidate, "target": target}
    return {"runner": runner, "installed": False, "status": "missing", "path": None, "target": None}


def _flag_values(args: list[str], *names: str) -> list[str]:
    out = []
    for i, a in enumerate(args):
        for name in names:
            if a == name and i + 1 < len(args):
                out.append(args[i + 1])
            elif a.startswith(name + "="):
                out.append(a.split("=", 1)[1])
    return out


def _flag_value(args: list[str], *names: str) -> str | None:
    values = _flag_values(args, *names)
    return values[-1] if values else None


def _read_toml(path: str) -> dict:
    try:
        import tomllib
        with open(path, "rb") as f:
            return tomllib.load(f)
    except (OSError, ValueError, ImportError):
        return {}


def _read_json_file(path: str) -> dict:
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def is_local_url(url: str) -> bool:
    from urllib.parse import urlparse
    host = (urlparse(url).hostname or "") if url else ""
    return host in LOCAL_HOSTS or host.endswith(".localhost")


def resolve_agent_target(runner: str, model: str | None, extra_cli: list[str], cwd: Path | None = None,
                         env: dict | None = None, home: str | None = None) -> tuple[str, str, str]:
    """Where an agent runs: (model, provider, "local" or "cloud"). A null model means the tool's own default."""
    env = os.environ if env is None else env
    home = home or os.path.expanduser("~")
    cwd = cwd or ROOT
    if runner == "codex":
        overrides = {k: v.strip("\"'") for k, v in (x.split("=", 1) for x in _flag_values(extra_cli, "-c", "--config")
                                                    if "=" in x)}
        model = model or _flag_value(extra_cli, "-m", "--model") or overrides.get("model")
        if "--oss" in extra_cli:
            return model or "(oss default)", _flag_value(extra_cli, "--local-provider") or "oss", "local"
        cfg = _read_toml(os.path.join(env.get("CODEX_HOME") or os.path.join(home, ".codex"), "config.toml"))
        profile = _flag_value(extra_cli, "-p", "--profile") or cfg.get("profile")
        prof = cfg.get("profiles", {}).get(profile, {}) if profile else {}
        model = model or prof.get("model") or cfg.get("model") or "(codex default)"
        provider = overrides.get("model_provider") or prof.get("model_provider") or cfg.get("model_provider") or "openai"
        base_url = cfg.get("model_providers", {}).get(provider, {}).get("base_url", "")
        return model, provider, "local" if provider in LOCAL_CODEX_PROVIDERS or is_local_url(base_url) else "cloud"
    if runner == "agy":
        settings = _read_json_file(os.path.join(home, ".gemini", "antigravity-cli", "settings.json"))
        model = model or _flag_value(extra_cli, "--model") or env.get("GEMINI_MODEL") or settings.get("model") \
            or "(agy default)"
        if "--remote-agent" in extra_cli:
            return model, "google-remote", "cloud"
        base_url = env.get("GOOGLE_GEMINI_BASE_URL", "") or settings.get("baseUrl", "")
        return (model, base_url, "local") if is_local_url(base_url) else (model, "google", "cloud")
    settings: dict = {}
    for path in (os.path.join(home, ".claude", "settings.json"), os.path.join(cwd, ".claude", "settings.json"),
                 os.path.join(cwd, ".claude", "settings.local.json")):
        settings.update(_read_json_file(path))
    model = model or _flag_value(extra_cli, "--model") or env.get("ANTHROPIC_MODEL") or settings.get("model") \
        or "(claude default)"
    if env.get("CLAUDE_CODE_USE_BEDROCK"):
        return model, "bedrock", "cloud"
    if env.get("CLAUDE_CODE_USE_VERTEX"):
        return model, "vertex", "cloud"
    base_url = env.get("ANTHROPIC_BASE_URL", "")
    return (model, base_url, "local") if is_local_url(base_url) else (model, "anthropic", "cloud")


def detect_agent_session(env: dict | None = None, home: str | None = None) -> dict | None:
    """The IDE, desktop or CLI agent that runs ./aim claim from inside its own session, or None."""
    env = os.environ if env is None else env
    if env.get("ANTIGRAVITY_AGENT"):
        base_url = env.get("GOOGLE_GEMINI_BASE_URL", "")
        provider, location = (base_url, "local") if is_local_url(base_url) else ("google", "cloud")
        return {"runner": "agy-app", "model": env.get("ANTIGRAVITY_MODEL") or env.get("GEMINI_MODEL") or "(desktop)",
                "provider": provider, "location": location, "mode": "session",
                "session_id": (env.get("ANTIGRAVITY_CONVERSATION_ID") or "")[:8] or None}
    for var, runner, name in (("CLAUDECODE", "claude", "claude-ide"), ("CODEX_THREAD_ID", "codex", "codex-app")):
        if env.get(var):
            model, provider, location = resolve_agent_target(runner, None, [], env=env, home=home)
            sid = env.get("CLAUDE_SESSION_ID") if runner == "claude" else env.get("CODEX_THREAD_ID")
            return {"runner": name, "model": model, "provider": provider, "location": location, "mode": "session",
                    "session_id": (sid or "")[:8] or None}
    return None


def agent_runs_dir() -> Path:
    """Run records live in the shared git directory, so every worktree sees every run."""
    return Path(git_common_dir()) / "aim-agents"


def write_agent_run(run: dict) -> None:
    d = agent_runs_dir()
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{run['step']}.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(run, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def read_agent_run(step_id: str) -> dict | None:
    return _read_json_file(str(agent_runs_dir() / f"{step_id}.json")) or None


def _etime_seconds(etime: str) -> int:
    days, _, rest = etime.rpartition("-")
    parts = [int(p) for p in rest.split(":")]
    while len(parts) < 3:
        parts.insert(0, 0)
    return int(days or 0) * 86400 + parts[0] * 3600 + parts[1] * 60 + parts[2]


UNKNOWN = "unknown"  # the process list cannot be read (a sandbox without ps)


def running_agents(ps_output: str | None = None) -> dict | None:
    """Live `./aim agent <step>` processes: {step: {"pid", "seconds", "args"}}; None without a process list."""
    if ps_output is None:
        try:
            r = subprocess.run(["ps", "-eo", "pid=,etime=,command="], text=True, capture_output=True)
        except (OSError, subprocess.SubprocessError):
            return None
        if r.returncode != 0:
            return None
        ps_output = r.stdout
    found = {}
    for line in ps_output.splitlines():
        parts = line.split(None, 2)
        if len(parts) < 3:
            continue
        pid, etime, command = parts
        m = re.search(r"(?:^|[\s/])aim(?:\.py)? agent(?:\s+(.*))?$", command)
        if not m:
            continue
        args = (m.group(1) or "").split()
        target = parse_agent_args(args, strict=False)[2]
        if target and re.fullmatch(r"[SI]\w+", target):
            found[target] = {"pid": int(pid), "seconds": _etime_seconds(etime), "args": args}
    return found


def _duration(seconds: float) -> str:
    seconds = int(seconds)
    if seconds < 3600:
        return f"{seconds // 60}m"
    if seconds < 86400:
        return f"{seconds // 3600}h{seconds % 3600 // 60:02d}m"
    return f"{seconds // 86400}d{seconds % 86400 // 3600}h"


def _where(run: dict) -> str:
    return f"{run['runner']} {run['model']} on {run['provider']} ({run['location']})"


def agent_status_line(step_id: str, run: dict | None, live, now_ts: float | None = None) -> str:
    """One line: does an agent work on the step now, which one and where it runs."""
    import time
    now_ts = now_ts or time.time()
    if run and run.get("mode") == "session" and (not live or live == UNKNOWN):
        ago_ = f" {_duration(now_ts - run['started'])} ago" if run.get("started") else ""
        sid = f", session {run['session_id']}" if run.get("session_id") else ""
        return f"session started{ago_}: {_where(run)}{sid}"
    if live == UNKNOWN:
        if not run:
            return "agent status unknown (process list unavailable)"
        if run.get("ended") is not None:
            return (f"agent status unknown (process list unavailable; last: {_where(run)}, exited "
                    f"{run.get('exit_code')} {_duration(now_ts - run['ended'])} ago)")
        return f"agent status unknown (process list unavailable; recorded: {_where(run)}, {run['mode']}, pid {run['pid']})"
    if run and live and live["pid"] == run.get("pid"):
        return f"running {_duration(live['seconds'])}: {_where(run)}, {run['mode']}, pid {run['pid']}"
    if live:
        opts, _, _, extra = parse_agent_args(live["args"], strict=False)
        runner = opts["runner"] or agent_config()["default_runner"]
        model, provider, location = resolve_agent_target(runner, opts["model"] or agent_config()[runner].get("model"), extra)
        return (f"running {_duration(live['seconds'])}: {runner} {model} on {provider} ({location}), "
                f"pid {live['pid']} (from the process list)")
    if not run:
        return "no agent running"
    if run.get("ended") is not None:
        return (f"no agent running (last: {_where(run)}, exited {run.get('exit_code')} "
                f"{_duration(now_ts - run['ended'])} ago)")
    return f"no agent running (last: {_where(run)}, stopped without an exit code)"


def agent_line(step_id: str, live=None) -> str:
    live_all = running_agents() if live is None else live
    return agent_status_line(step_id, read_agent_run(step_id), UNKNOWN if live_all is None else live_all.get(step_id))


def record_session(step_id: str) -> None:
    """./aim claim from inside an agent's own session: record which agent and model work on the step."""
    import time
    session = detect_agent_session()
    run = read_agent_run(step_id)
    if session and not (run and run.get("mode") != "session" and run.get("ended") is None):
        write_agent_run({"step": step_id, **session, "pid": None, "cwd": str(ROOT), "started": time.time(),
                         "ended": None, "exit_code": None})


def format_runner_probe(info: dict, acfg: dict) -> str:
    name = f"{info['runner']:<6}"
    if not info["installed"]:
        return f"{name}  missing"
    model, provider, location = resolve_agent_target(info["runner"], acfg[info["runner"]].get("model"), [])
    where = f"{model} on {provider} ({location})"
    if info["status"] == "sandbox-blocked":
        via = f"{info['path']} -> {info['target']}" if info.get("target") else info["path"]
        return f"{name}  installed ({via}; sandbox-blocked: run ./aim agent outside the sandbox) — {where}"
    return f"{name}  installed ({info['path']}) — {where}"


def cmd_runners(args) -> None:
    acfg = agent_config()
    for runner in RUNNERS:
        print(format_runner_probe(probe_runner(runner), acfg))
    print(f"\ndefault runner: {acfg['default_runner']} (tools/harness/config.json, \"agents\")")
    print("\nRouting by complexity (config.json \"routing\"; ./aim agent uses it when no runner is given):")
    for size, route in routing_table(acfg).items():
        model = route["model"] or acfg.get(route["runner"], {}).get("model") or "tool default"
        print(f"  {size:<4} → {route['runner']:<6} {model}" + (f"  {' '.join(route['args'])}" if route["args"] else ""))


def parse_agent_args(args: list[str], strict: bool = True) -> tuple[dict, set, str | None, list[str]]:
    """`./aim agent` arguments → (options, flags, target step, extra CLI arguments after --).

    strict=False reads the command line of a live process, split on spaces by `ps`: a quoted `--prompt` text is
    then many words, so parsing stops at `--prompt`, an unknown option is ignored instead of ending the program,
    and the target is the first plain word.
    """
    extra_cli: list[str] = []
    if "--" in args:
        i = args.index("--")
        args, extra_cli = args[:i], args[i + 1:]
    opts = {"runner": None, "model": None, "prompt": None, "complexity": None, "agent": None}
    flags, target = set(), None
    it = iter(args)
    for a in it:
        if a == "--prompt" and not strict:
            break
        if a in ("--runner", "--model", "--prompt", "--complexity", "--agent"):
            opts[a[2:]] = next(it, None)
        elif "=" in a and a.split("=", 1)[0] in ("--runner", "--model", "--prompt", "--complexity", "--agent"):
            k, v = a.split("=", 1)
            opts[k[2:]] = v
        elif a in ("--headless", "--dry-run", "--auto", "--force"):
            flags.add(a[2:])
        elif a in RUNNERS and opts["runner"] is None:
            opts["runner"] = a
        elif a.startswith("-"):
            if strict:
                sys.exit(f"unknown option {a} (./aim help)")
        elif strict or target is None:
            target = a
    return opts, flags, target, extra_cli


def agent_mode_text(step_id: str, agent: str, headless: bool, auto: bool, extra: str | None) -> str:
    lines = ["", "## How this session runs", ""]
    if auto:
        lines.append("Autonomous mode: never ask the owner for confirmation and never wait for input. When the "
                     f"checks pass and the handoff is complete, run `./aim pr {step_id} --agent {agent}` yourself: "
                     "it pushes the branch, opens the PR and moves the step to review. Never merge. A choice that is "
                     f"the owner's: `./aim propose …`, `./aim block {step_id} --reason \"…\"`, `./aim handoff …`, stop. "
                     "Never call a model API and never start a live run: those need the owner's explicit "
                     "authorization even in this mode.")
    elif headless:
        lines.append("Unattended session: nobody answers questions. Do not push and do not open a PR. When you finish "
                     f"or stop, run `./aim handoff {step_id} --agent {agent} …`; a choice for the owner is "
                     "`./aim propose …` plus `./aim block …`.")
    else:
        lines.append(f"Ask the owner before running `./aim pr {step_id}` (it pushes and opens the PR).")
    lines.append("Use the gh CLI for GitHub (issues, PRs, CI), not a GitHub connector or MCP tool. Commits and PRs "
                 "carry no Co-Authored-By trailer and no \"Generated with\" line.")
    if extra:
        lines.append(f"Additional instructions from the owner: {extra}")
    return "\n".join(lines) + "\n"


def runner_command(runner: str, acfg: dict, model: str | None, headless: bool, auto: bool, cwd: Path,
                   extra_cli: list[str], prompt: str) -> list[str]:
    common = git_common_dir()
    if runner == "codex":
        cmd = ["codex"]
        if auto and not headless:
            cmd += acfg["codex"]["auto_args"]  # the approval policy is a top-level option
        if headless:
            cmd += ["exec"] + acfg["codex"]["headless_args"]
        roots = []
        for p in acfg["codex"]["sandbox_writable_roots"]:
            p = common if p == ".git" else os.path.expanduser(p)
            roots.append(p if os.path.isabs(p) else str(ROOT / p))
        cmd += ["-s", "workspace-write", "-c", "sandbox_workspace_write.writable_roots=" + json.dumps(roots)]
        if acfg["codex"].get("network_access"):
            cmd += ["-c", "sandbox_workspace_write.network_access=true"]
        if model:
            cmd += ["-m", model]
        return cmd + ["-C", str(cwd)] + extra_cli + [prompt]
    cmd = [runner] + (["--model", model] if model else [])
    if auto:
        cmd += acfg[runner]["auto_args"]
    elif headless:
        cmd += acfg[runner]["headless_args"]
    cmd += ["--add-dir", common]  # worktrees write to the shared git directory
    if runner == "agy":
        return cmd + extra_cli + (["-p", prompt] if headless else ["-i", prompt])
    return cmd + extra_cli + (["-p", prompt] if headless else [prompt])


def agent_child_env(runner: str) -> dict:
    env = dict(os.environ)
    if runner == "claude":
        for key in CLAUDE_NESTED_ENV_VARS:  # a claude started from a Claude Code session is its own session
            env.pop(key, None)
    return env


def ready_steps(complexities: list[str] | None = None) -> list[dict]:
    data, dec = load(), load_decisions()
    busy = {r["item"]["id"] for r in elsewhere() if r["kind"] == "step"}
    return [t for t in ready(data, dec) if not is_check(t) and t["id"] not in busy
            and (not complexities or t.get("complexity") in complexities)]


def routing_table(acfg: dict | None = None) -> dict:
    """Complexity → {"runner", "model", "args"} from config.json "routing" (missing sizes use the default runner)."""
    acfg = acfg or agent_config()
    table = {}
    for size in COMPLEXITIES:
        route = dict(config().get("routing", {}).get(size) or {})
        route.setdefault("runner", acfg["default_runner"])
        route.setdefault("model", None)
        route.setdefault("args", [])
        table[size] = route
    return table


def choose_runner(t: dict, opts: dict, acfg: dict) -> tuple[str, str | None, list[str], str]:
    """Runner, model, extra CLI arguments and the reason: the command line, then the step's own agent when it is
    resumed, then the routing table by complexity, then the default runner."""
    if opts["runner"]:
        runner, route_args, why = opts["runner"], [], f"runner {opts['runner']} from the command line"
        model = opts["model"] or acfg.get(runner, {}).get("model")
    elif t["status"] == "in_progress" and t.get("owner") in RUNNERS:
        runner, route_args, why = t["owner"], [], f"runner {t['owner']}: it already works on {t['id']}"
        model = opts["model"] or acfg[runner].get("model")
    elif t.get("complexity"):
        route = routing_table(acfg)[t["complexity"]]
        runner, route_args = route["runner"], list(route["args"])
        model = opts["model"] or route["model"] or acfg.get(runner, {}).get("model")
        why = f"complexity {t['complexity']} → {runner}" + (f" {route['model']}" if route["model"] else "") \
            + (f" {' '.join(route_args)}" if route_args else "") + " (config.json \"routing\")"
    else:
        runner, route_args, why = acfg["default_runner"], [], f"no complexity: default runner {acfg['default_runner']}"
        model = opts["model"] or acfg[runner].get("model")
    if runner not in RUNNERS:
        sys.exit(f"the runner is claude, codex or agy, not {runner}")
    return runner, model, route_args, why


def cmd_agent(args) -> None:
    import time
    opts, flags, target, extra_cli = parse_agent_args(args.rest)
    acfg = agent_config()
    headless, auto, dry = "headless" in flags, "auto" in flags, "dry-run" in flags
    if target in (None, "next"):
        complexities = parse_complexity(opts["complexity"])
        candidates = ready_steps(complexities)
        if not candidates:
            sys.exit("No ready step" + (f" with complexity {', '.join(complexities)}" if complexities else "")
                     + " (./aim next).")
        target = candidates[0]["id"]
    data = load()
    t = item_by_id(data, target)
    if is_check(t):
        sys.exit(f"{t['id']} is an owner check: nobody runs an agent on it.")
    runner, model, route_args, why = choose_runner(t, opts, acfg)
    extra_cli = route_args + extra_cli
    agent = opts["agent"] or runner
    if not dry:
        probe = probe_runner(runner)
        if not probe["installed"]:
            sys.exit(f"{runner} is not on PATH (./aim runners).")
        if probe["status"] == "sandbox-blocked":
            sys.exit(f"{runner} is installed ({probe['path']}) but blocked by the current sandbox; "
                     "run ./aim agent outside the sandbox.")
    waits = deps_open(data, t, load_decisions())
    if waits and dry and "force" not in flags:
        print(f"# note: {t['id']} waits for {', '.join(waits)}; without --dry-run the claim refuses it")
    main_root = main_checkout()
    cwd = main_root / config()["worktrees"] / t["id"].lower()
    if not dry and (t["status"] != "in_progress" or t.get("owner") != agent or not cwd.exists()):
        cmd_claim(argparse.Namespace(id=t["id"], agent=agent, worktree=True, slug=None, force="force" in flags))
    if cwd.exists():
        _switch_root(cwd)
    t = item_by_id(load(), target)
    cmd_prompt(argparse.Namespace(id=t["id"], tool="codex" if runner == "codex" else "claude", agent=agent,
                                  inline=False, quiet=True))
    prompt = (PROMPTS / f"{t['id']}-{'codex' if runner == 'codex' else 'claude'}.md").read_text(encoding="utf-8")
    prompt += agent_mode_text(t["id"], agent, headless, auto, opts["prompt"])
    if t["status"] == "in_progress":
        prompt = re.sub(rf"(?m)^\./aim claim {t['id']} .*$", "# already claimed for you: do not run ./aim claim again",
                        prompt)
    cmd = runner_command(runner, acfg, model, headless, auto, cwd, extra_cli, prompt)
    mode = ("headless" if headless else "interactive") + (" + auto (no confirmations)" if auto else "")
    real_model, provider, location = resolve_agent_target(runner, model, extra_cli, cwd=cwd)
    print(f"# {t['id']} {plain(t['title'])[:100]}")
    print(f"# {why}")
    print(f"# runner={runner} model={real_model} provider={provider} ({location}) mode={mode} cwd={cwd}")
    if dry:
        print(" ".join(shlex.quote(c) if "\n" not in c else "'<prompt>'" for c in cmd))
        return
    run = {"step": t["id"], "runner": runner, "model": real_model, "provider": provider, "location": location,
           "mode": "headless" if headless else "auto" if auto else "interactive", "pid": os.getpid(), "cwd": str(cwd),
           "started": time.time(), "ended": None, "exit_code": None}
    log = None
    if headless:
        logs = main_root / "var" / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        log = logs / f"{t['id']}-{runner}-{dt.datetime.now():%Y%m%d-%H%M}.log"
        run["log"] = str(log)
        print(f"# log: {log}")
    write_agent_run(run)
    code = None
    try:
        if log:
            with log.open("w", encoding="utf-8") as f:
                proc = subprocess.Popen(cmd, cwd=cwd, env=agent_child_env(runner), stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT, text=True, stdin=subprocess.DEVNULL)
                for line in proc.stdout:
                    sys.stdout.write(line)
                    f.write(line)
                code = proc.wait()
        else:
            code = subprocess.run(cmd, cwd=cwd, env=agent_child_env(runner)).returncode
    finally:
        run.update(ended=time.time(), exit_code=code)
        write_agent_run(run)
    after = item_by_id(load(), t["id"])
    if after["status"] == "in_progress" and (headless or auto):
        print(f"\nWarning: {t['id']} is still in progress: the agent did not reach ./aim pr, review or block. "
              f"Read {'the log' if log else 'the session'}, then ./aim handoff {t['id']} yourself if needed.")
    sys.exit(code)


def step_for_branch(branch: str) -> dict | None:
    data = load()
    for t in data["steps"]:
        if t.get("branch") == branch:
            return t
    m = re.match(r"feat/([si]\w+?)-", branch)
    if m:
        for t in data["steps"]:
            if t["id"].lower() == m.group(1):
                return t
    return None


def cmd_pr(args) -> None:
    branch = git("rev-parse", "--abbrev-ref", "HEAD")
    t = item_by_id(load(), args.id) if args.id else step_for_branch(branch)
    if not t:
        sys.exit(f"branch {branch} is not a step branch: ./aim pr <step> from the step's worktree.")
    if branch in (config()["base_branch"], "HEAD"):
        sys.exit(f"you are on {branch}: run ./aim pr in the step's worktree.")
    if git("status", "--porcelain"):
        sys.exit("uncommitted changes: commit first.")
    repo = config()["github"]
    subprocess.run(["git", "push", "-u", "origin", branch], cwd=ROOT, check=True)
    existing = gh_json("pr", "list", "--head", branch, "--json", "number,url")
    if existing:
        number, url = existing[0]["number"], existing[0]["url"]
        print(f"PR already open: {url}")
    else:
        chat = t.get("current_chat")
        body = [f"Roadmap step {t['id']}: {plain(t['title'])}", ""]
        body += [f"Closes #{n}" for n in t.get("issues", []) if args.closes]
        body += [f"Refs #{n}" for n in t.get("issues", []) if not args.closes]
        if chat:
            body += ["", f"Handoff: `docs/plans/handoffs/chat-{chat:02d}.md` (verification, decisions, next step)."]
        body += ["", "Checks: `./aim check baseline`; the handoff lists the commands and results."]
        title = args.title or plain(t["title"]).split(" — ")[0][:80]
        out = subprocess.run(["gh", "pr", "create", "-R", repo, "--base", config()["base_branch"], "--head", branch,
                              "--title", f"{t['id']}: {title}", "--body", "\n".join(body)],
                             cwd=ROOT, capture_output=True, text=True)
        if out.returncode != 0:
            sys.exit(out.stderr.strip())
        url = out.stdout.strip().splitlines()[-1]
        number = int(url.rstrip("/").rsplit("/", 1)[-1])
        print(url)
    t = item_by_id(load(), t["id"])
    if t["status"] == "review" and number in t.get("prs", []):
        return
    try:
        cmd_review(argparse.Namespace(id=t["id"], pr=number, agent=args.agent, force=False))
    except SystemExit as e:
        print(f"PR #{number} is open, but the step stays in progress: {e}\n"
              f"Complete the handoff, commit, then ./aim pr {t['id']} again.")
        return
    git("add", "docs/plans")
    git("commit", "-q", "-m", f"Mark {t['id']} in review (#{number})")
    subprocess.run(["git", "push", "-q", "origin", branch], cwd=ROOT, check=True)
    print(f"{t['id']} in review with PR #{number}; docs/plans committed and pushed.")


def _switch_root(path: Path) -> None:
    global ROOT
    ROOT = path
    _rebind_paths()


READ_ONLY_TOOLS = ["Read", "Grep", "Glob", "Bash(./aim status:*)", "Bash(./aim show:*)", "Bash(./aim log:*)",
                   "Bash(./aim next:*)", "Bash(./aim decisions:*)", "Bash(./aim worktrees:*)", "Bash(./aim check stack:*)",
                   "Bash(git log:*)", "Bash(git --no-pager log:*)", "Bash(git status:*)", "Bash(git diff:*)",
                   "Bash(gh pr view:*)", "Bash(gh pr list:*)", "Bash(gh issue view:*)", "Bash(gh run view:*)",
                   "Bash(curl -s http://127.0.0.1:*)", "Bash(ls:*)", "Bash(cat:*)"]


def cmd_ask(args) -> None:
    import shutil
    if not shutil.which(args.tool):
        sys.exit(f"'{args.tool}' is not on PATH.")
    data = load()
    question, about = args.question, None
    if question is None:
        question = args.id_or_question
    else:
        about = item_by_id(data, args.id_or_question)
    context = []
    if about:
        context.append(f"{about['id']} ({step_state_text(about)}): {plain(about['title'])}")
        context += [f"Depends on: {depends_text(about)}"]
        for n in about.get("chats", [])[-2:]:
            if handoff_path(n).exists():
                context.append(f"Handoff: docs/plans/handoffs/chat-{n:02d}.md")
        if about.get("worktree"):
            context.append(f"Worktree: {about['worktree']} (branch {about.get('branch')})")
    prompt = textwrap.dedent("""\
        You answer a question from the owner of the AIM-PRO prototype repository at {root}.
        Read-only: do not create, modify or delete any file, do not claim or close steps, do not change git state,
        never call a model API or start a live run. You may read files, run ./aim status|show|log|next|decisions|
        worktrees|check stack, git log/status/diff, gh pr/issue/run view, and curl the local stack on 127.0.0.1.
        Never print secret values: say which file and variable hold them.
        Answer in Italian, in at most 15 lines, concrete, with the evidence (file paths, commands, URLs) and, if
        useful, the next command to run.

        Question: {q}

        Context:
        {ctx}

        Useful files: AGENTS.md, docs/plans/prototype-roadmap.md, docs/plans/STATUS.md, docs/plans/DECISIONS.md,
        docs/plans/harness-guide.md, the latest docs/plans/handoffs/chat-NN.md, docs/guides/.
        """).format(root=ROOT, q=question, ctx="\n".join(context) or "(no step given)")
    logs = main_checkout() / "var" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    out = logs / f"ask-{(about['id'] if about else 'general')}-{dt.datetime.now().strftime('%Y%m%d-%H%M%S')}.md"
    if args.tool == "codex":
        cmd = ["codex", "exec", "-s", "read-only", "-o", str(out), prompt]
    else:
        cmd = ["claude", "-p", prompt, "--permission-mode", "default", "--allowedTools", *READ_ONLY_TOOLS]
    print(f"Asking {args.tool} (read-only){' about ' + about['id'] if about else ''}…\n", flush=True)
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    answer = out.read_text(encoding="utf-8") if out.exists() and out.stat().st_size else r.stdout
    out.write_text(answer, encoding="utf-8")
    print(answer.strip() or r.stderr.strip())
    print(f"\n(saved to {out})")


def latest_change(path: Path, skip=("/.git/", "/node_modules/", "/.venv/", "/var/", "/__pycache__/", "/dist/")) -> float | None:
    newest = None
    for dirpath, dirnames, filenames in os.walk(path):
        dirnames[:] = [d for d in dirnames if f"/{d}/" not in skip and d not in (".worktrees", "test-results", "playwright-report")]
        for name in filenames:
            try:
                m = os.stat(os.path.join(dirpath, name)).st_mtime
            except OSError:
                continue
            newest = m if newest is None or m > newest else newest
    return newest


def ago(ts: float | None) -> str:
    if ts is None:
        return "never"
    s = int(dt.datetime.now().timestamp() - ts)
    return f"{s // 60} min ago" if s < 3600 else f"{s // 3600} h {s % 3600 // 60} min ago"


def agent_processes() -> list[str]:
    """Rough count of agent tools running on this machine (one tool may use several processes)."""
    out = subprocess.run(["ps", "-eo", "command"], capture_output=True, text=True).stdout.splitlines()[1:]
    kinds = {
        "Claude Code (CLI / desktop)": lambda c: ("/.local/bin/claude" in c or "claude-code/" in c) and "--output-format" in c,
        "Claude Code unattended (-p)": lambda c: "/claude -p" in c or c.startswith("claude -p"),
        "Codex CLI / app sessions": lambda c: "app-server-daemon" in c,
        "Codex exec (unattended)": lambda c: "codex" in c and " exec " in c and "exec-server" not in c,
        "Antigravity CLI": lambda c: c.startswith("agy ") or "/agy " in c,
    }
    rows = []
    for name, test in kinds.items():
        n = sum(1 for c in out if test(c))
        if n:
            rows.append(f"{name:30} {n} process{'es' if n > 1 else ''}")
    return rows


def open_prs() -> list[dict] | None:
    try:
        return gh_json("pr", "list", "--state", "open", "--json", "number,title,headRefName,statusCheckRollup,isDraft")
    except (RuntimeError, FileNotFoundError, ValueError):
        return None


def watch_once() -> tuple[list[str], dict]:
    data, dec = load(), load_decisions()
    st = {t["id"]: t for t in items(data)}
    lines = [f"AIM-PRO roadmap — {now()}   (Ctrl-C to stop)", ""]
    for mid, m in data["milestones"].items():
        done = sum(1 for x in m["steps"] if st.get(x, {}).get("status") in FINISHED)
        lines.append(f"{mid}  {'█' * done}{'░' * (len(m['steps']) - done)} {done}/{len(m['steps'])}  {m['title'][:60]}")
    active = {t["id"]: (t, ROOT) for t in items(data) if t["status"] in ("in_progress", "review", "blocked")}
    proposals = {d["id"]: d for d in dec["decisions"] if d["status"] == "proposed"}
    for r in elsewhere():
        if r["kind"] == "step":
            active[r["item"]["id"]] = (r["item"], r["worktree"]["path"])
        else:
            proposals.setdefault(r["item"]["id"], r["item"])
    lines += ["", "Active steps:"]
    live = running_agents()
    for t, where in active.values():
        change = latest_change(where) if t["status"] == "in_progress" else None
        stale = t["status"] == "in_progress" and (change is None or dt.datetime.now().timestamp() - change > 20 * 60)
        lines.append(f"  {ICON[t['status']]} {t['id']:<6} {t.get('owner') or '-':10} {step_state_text(t)[:40]:40} "
                     f"{rel(where)}" + (f"  last change {ago(change)}" if t["status"] == "in_progress" else "")
                     + ("  ⚠ quiet for 20+ min" if stale else ""))
        if t["status"] == "in_progress":
            lines.append(f"           agent: {agent_line(t['id'], live)}")
    if not active:
        lines.append("  nothing")
    prs = open_prs()
    lines += ["", "Open PRs:"]
    if prs is None:
        lines.append("  (gh unavailable)")
    else:
        lines += [f"  #{p['number']:<5} {ci_state(p['statusCheckRollup']):11} {'draft ' if p.get('isDraft') else ''}"
                  f"{p['title'][:70]}" for p in prs] or ["  none"]
    checks = [t for t in ready(data, dec) if is_check(t)]
    lines += ["", "Waiting for YOU:"]
    lines += [f"  ☐ {t['id']} {plain(t['title'])[:90]}   → ./aim show {t['id']}" for t in checks]
    lines += [f"  ? {d['id']} {plain(d.get('proposal', ''))[:80]}   → ./aim accept {d['id']}" for d in proposals.values()]
    if not checks and not proposals:
        lines.append("  nothing")
    steps_ready = [t["id"] for t in ready(data, dec) if not is_check(t) and t["id"] not in active]
    lines += ["", "Ready for an agent: " + (", ".join(steps_ready) or "none")]
    procs = agent_processes()
    lines += ["", "Agent tools running (indicative):"] + ([f"  {p}" for p in procs] or ["  none found"])
    latest = latest_handoffs(1)
    if latest:
        lines += ["", f"Last handoff: chat-{latest[0][0]:02d} {latest[0][2][:90]}"]
    logs_dir = main_checkout() / "var" / "logs"
    logs = sorted(logs_dir.glob("*.log"), key=lambda p: p.stat().st_mtime) if logs_dir.exists() else []
    if logs:
        tail = [l.rstrip() for l in logs[-1].read_text(encoding="utf-8", errors="replace").splitlines() if l.strip()][-4:]
        lines += ["", f"Latest unattended log: {logs[-1].name} ({ago(logs[-1].stat().st_mtime)})"] + [f"  {l[:110]}" for l in tail]
    state = {"active": {k: v[0]["status"] for k, v in active.items()}, "proposals": set(proposals),
             "checks": {t["id"] for t in checks},
             "failing": {p["number"] for p in prs or [] if ci_state(p["statusCheckRollup"]) == "CI failing"}}
    return lines, state


def notify(title: str, msg: str) -> None:
    if sys.platform == "darwin":
        subprocess.run(["osascript", "-e", f'display notification "{msg}" with title "{title}"'], capture_output=True)


def watch_events(before: dict, after: dict) -> list[str]:
    events = []
    for sid, status in after["active"].items():
        if before["active"].get(sid) != status and status in ("review", "blocked"):
            events.append(f"{sid} is {status}")
    for sid in set(before["active"]) - set(after["active"]):
        events.append(f"{sid} is no longer active")
    events += [f"{d} waits for your decision" for d in after["proposals"] - before["proposals"]]
    events += [f"owner check {c} is ready" for c in after["checks"] - before["checks"]]
    events += [f"CI fails on PR #{n}" for n in after["failing"] - before["failing"]]
    return events


def cmd_watch(args) -> None:
    import time
    before = None
    try:
        while True:
            lines, state = watch_once()
            print("\033[2J\033[H" + "\n".join(lines), flush=True)
            if args.once:
                return
            if before is not None:
                for e in watch_events(before, state):
                    notify("AIM-PRO roadmap", e)
            before = state
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print()


# ----------------------------------------------------------------- CLI

HELP = """aim — AIM-PRO prototype roadmap harness (run from the repository root or a worktree)

  status [--all] [--complexity xs,s]
                             milestones, open steps, agents at work, owner checks, decisions (regenerates the plan files)
  next [--complexity m]      what can start now (with its complexity), what is active, decisions waiting for the owner
  show S13b                  one step or owner check: state, dependencies, roadmap section
  prompt S13b [--tool claude|codex|chatgpt|generic] [--agent NAME] [--inline]
                             self-contained brief for a coding agent (saved in var/prompts/)
  claim S13b --agent NAME [--worktree] [--slug words] [--force]
                             in progress, next chat number; --worktree creates .worktrees/<step> from origin/main
  handoff S13b --agent NAME --done "…" --next "…" [--verify "…"] [--problems "…"] [--status blocked|in_progress]
                             write docs/plans/handoffs/chat-NN.md from the template, or append an update
  review S13b --pr 160 [--agent NAME]    PR published, handoff complete
  done S13b | C1             after the merge (owner checks: the owner only)
  block S13b --reason "…" | reset S13b | skip S13b (owner)
  decisions [--all]          open and proposed decisions
  propose [D16] "proposal" --why "…" [--question "…"] [--blocks S14] [--agent NAME] [--revise]
                             an agent's proposal (new id when none is given); never implement before acceptance
  accept D16 ["final text"] | reject D16 --why "…"     the owner's answer (owner only)
  check baseline|baseline:quick|baseline:apps|stack|M3|S13b
                             run the baseline, live stack health, a milestone or a step's verify commands
  log [-n 3]                 latest handoffs and their next step
  agent [S13b|next] [claude|codex|agy] [--model M] [--complexity C] [--auto] [--headless] [--agent NAME]
        [--prompt "…"] [--dry-run] [--force] [-- CLI ARGS]
                             claim the step (default: next ready, filtered by --complexity) with its worktree and
                             start a coding agent there; --auto: no confirmations, the agent opens the PR itself;
                             --headless: no terminal UI, log in var/logs; runner and model from config.json "agents"
  runners                    agent CLIs (claude, codex, agy): installed, sandbox-blocked or missing; model and provider
  pr [S13b] [--agent NAME] [--title "…"] [--closes]
                             push the step branch, open its PR (Refs, or Closes with --closes, the step's issues),
                             then review: step in review, docs/plans committed and pushed
  ask [S13b|C1] "question" [--tool claude|codex]
                             read-only agent answer from the repository, the plan, GitHub and the running stack
  watch [--interval 30] [--once]
                             live view: milestones, active steps in every worktree, open PRs and CI,
                             what waits for you, agent processes, latest unattended log; macOS notifications
  investigate "question" --blocks S14 [--options "A; B"] [--criteria "x; y"] [--context "…"]
                             open decision D<n> with a brief in docs/plans/investigations/, investigation I<n>;
                             the blocked steps wait until the owner accepts D<n>
  add S16 "title" [--milestone M4] [--depends S15] [--decisions D40] [--complexity L] [--phase …]
      [--depends-note "…"] [--after S15]
  add C4 "title" --todo "what the owner does; …" [--depends S20] [--milestone M4]
  add M4 "title" [--steps S16,S17]
                             add a step, an owner check or a milestone to steps.json (in a PR the owner merges);
                             ids, dependencies, decisions and milestones are checked
  worktrees [--fetch]        every worktree: branch, ahead/behind main, uncommitted changes, last change, claims
  issues [--all] [--sync]    GitHub issues and PRs of the steps, CI of open PRs, unlinked open PRs;
                             --sync closes steps in review whose last PR is merged
  render [--check] | selfcheck
                             regenerate the plan files | validate data, guide and generated files
"""

COMMANDS = ["status", "next", "show", "prompt", "claim", "handoff", "review", "done", "block", "reset", "skip",
            "decisions", "propose", "accept", "reject", "check", "log", "render", "selfcheck",
            "agent", "runners", "pr", "ask", "watch", "investigate", "add", "worktrees", "issues"]


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="aim", add_help=False)
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("help")
    s = sub.add_parser("status"); s.add_argument("--all", action="store_true"); s.add_argument("--complexity")
    s = sub.add_parser("next"); s.add_argument("--complexity")
    s = sub.add_parser("show"); s.add_argument("id")
    s = sub.add_parser("prompt"); s.add_argument("id")
    s.add_argument("--tool", default="claude", choices=["claude", "codex", "chatgpt", "generic"])
    s.add_argument("--agent"); s.add_argument("--inline", action="store_true")
    s = sub.add_parser("claim"); s.add_argument("id"); s.add_argument("--agent", required=True)
    s.add_argument("--worktree", action="store_true"); s.add_argument("--slug"); s.add_argument("--force", action="store_true")
    s = sub.add_parser("handoff"); s.add_argument("id"); s.add_argument("--agent", required=True)
    s.add_argument("--done", required=True); s.add_argument("--next", required=True)
    s.add_argument("--verify"); s.add_argument("--problems"); s.add_argument("--status", choices=["blocked", "in_progress"])
    s = sub.add_parser("review"); s.add_argument("id"); s.add_argument("--pr", type=int); s.add_argument("--agent")
    s.add_argument("--force", action="store_true")
    s = sub.add_parser("done"); s.add_argument("id"); s.add_argument("--agent"); s.add_argument("--force", action="store_true")
    s.add_argument("--yes", action="store_true")
    for name in ("reset", "skip"):
        s = sub.add_parser(name); s.add_argument("id"); s.add_argument("--agent"); s.add_argument("--yes", action="store_true")
    s = sub.add_parser("block"); s.add_argument("id"); s.add_argument("--reason", required=True); s.add_argument("--agent")
    s = sub.add_parser("decisions"); s.add_argument("--all", action="store_true")
    s = sub.add_parser("propose"); s.add_argument("args", nargs="+"); s.add_argument("--why", required=True)
    s.add_argument("--question"); s.add_argument("--blocks"); s.add_argument("--agent"); s.add_argument("--revise", action="store_true")
    s = sub.add_parser("accept"); s.add_argument("id"); s.add_argument("text", nargs="?"); s.add_argument("--yes", action="store_true")
    s = sub.add_parser("reject"); s.add_argument("id"); s.add_argument("--why", required=True); s.add_argument("--yes", action="store_true")
    s = sub.add_parser("check"); s.add_argument("target")
    s = sub.add_parser("log"); s.add_argument("-n", type=int, default=3)
    s = sub.add_parser("render"); s.add_argument("--check", action="store_true")
    sub.add_parser("selfcheck")
    s = sub.add_parser("agent", prefix_chars="+"); s.add_argument("rest", nargs=argparse.REMAINDER)
    sub.add_parser("runners")
    s = sub.add_parser("pr"); s.add_argument("id", nargs="?"); s.add_argument("--agent"); s.add_argument("--title")
    s.add_argument("--closes", action="store_true")
    s = sub.add_parser("ask"); s.add_argument("id_or_question"); s.add_argument("question", nargs="?")
    s.add_argument("--tool", default="claude", choices=["claude", "codex"])
    s = sub.add_parser("watch"); s.add_argument("--interval", type=int, default=30); s.add_argument("--once", action="store_true")
    s = sub.add_parser("investigate"); s.add_argument("question"); s.add_argument("--blocks")
    s.add_argument("--options"); s.add_argument("--criteria"); s.add_argument("--context")
    s = sub.add_parser("add"); s.add_argument("id"); s.add_argument("title")
    for flag in ("--milestone", "--depends", "--decisions", "--complexity", "--phase", "--depends-note", "--after",
                 "--todo", "--steps"):
        s.add_argument(flag)
    s = sub.add_parser("worktrees"); s.add_argument("--fetch", action="store_true")
    s = sub.add_parser("issues"); s.add_argument("--all", action="store_true"); s.add_argument("--sync", action="store_true")
    args = p.parse_args(argv)
    if args.cmd in (None, "help"):
        print(HELP)
        return
    if args.cmd == "propose":
        if len(args.args) == 2 and re.fullmatch(r"[A-Za-z][\w-]*", args.args[0]):
            args.id, args.text = args.args
        elif len(args.args) == 1:
            args.id, args.text = None, args.args[0]
        else:
            sys.exit('Usage: ./aim propose [D16] "proposal" --why "…"')
    handlers = {
        "status": cmd_status, "next": cmd_next, "show": cmd_show, "prompt": cmd_prompt, "claim": cmd_claim,
        "handoff": cmd_handoff, "review": cmd_review, "done": cmd_done, "reset": cmd_simple, "skip": cmd_simple,
        "block": cmd_block, "decisions": cmd_decisions, "propose": cmd_propose, "accept": cmd_accept,
        "reject": cmd_reject, "check": cmd_check, "log": cmd_log, "render": cmd_render, "selfcheck": cmd_selfcheck,
        "agent": cmd_agent, "runners": cmd_runners, "pr": cmd_pr, "ask": cmd_ask, "watch": cmd_watch, "investigate": cmd_investigate, "add": cmd_add,
        "worktrees": cmd_worktrees, "issues": cmd_issues,
    }
    handlers[args.cmd](args)


if __name__ == "__main__":
    main()
