# Harness guide: running the roadmap with `./aim`

`./aim` keeps the [prototype roadmap](prototype-roadmap.md) moving across chats and coding agents (Claude Code,
Codex, ChatGPT, others). It does the bookkeeping of the roadmap's working protocol: which step can start, who is
on it, which chat number it gets, the handoff, the PR, the decisions waiting for the owner. It is one Python file
with the standard library only (`tools/harness/aim.py`); `./aim help` lists every command.

The owner's day-to-day guide, in Italian, is [harness-guide.it.md](../guides/harness-guide.it.md).

Run it from the repository root or from a step's worktree:

```bash
cd /Users/juridirocco/development/py-prototype
./aim status
```

## Files

| File | What it is | Who changes it |
| --- | --- | --- |
| [steps.json](steps.json) | Steps S01…, owner checks C1…, milestones M1… (status, dependencies, decisions, issues, PRs, chats) | `./aim` commands; new steps, owner checks and milestones with `./aim add`, in a PR the owner merges |
| [decisions.json](decisions.json) | Every decision: open, proposed, accepted, rejected, superseded | `./aim propose` (agents), `./aim accept` / `reject` (owner) |
| [STATUS.md](STATUS.md) | Board: milestones, active steps, ready steps, steps, owner checks, latest handoffs | generated |
| [DECISIONS.md](DECISIONS.md) | Decision log grouped by status | generated |
| [prototype-roadmap.md](prototype-roadmap.md) | The plan; its step table and its decision table are generated blocks; the `### Sxx` sections stay hand-written guidance | the owner, in a PR |
| [handoffs/chat-NN.md](handoffs/) | One handoff per chat, written from the template by `./aim handoff` | the agent of that chat |
| `tools/harness/config.json` | GitHub repository, worktree folder, check commands, stack URLs | the owner |
| `var/prompts/` | Generated prompts (ignored by git) | `./aim prompt` |

Symbols: `·` todo, `▶` in progress, `■` blocked, `◆` review (PR open), `✓` done, `–` skipped. `← S13, C3` means
the item waits for S13 and the owner check C3; a decision id there means the decision is not accepted yet.

## For the owner: the work cycle

```
./aim watch                                   live view; leave it open in a terminal tab
./aim next                                    what can start, what is active, decisions waiting for you
./aim agent S13b codex                        claim + worktree + prompt + start the agent
      (or ./aim prompt S13b and paste the brief into any agent)
      … the agent works in .worktrees/s13b, writes the handoff, then ./aim pr opens
        the PR and moves the step to review …
review and merge the PR
./aim issues --sync                           closes the steps whose PR is merged (in the next PR)
```

Your part: choose the next step, answer decisions, do the owner checks (C1…), review and merge the PRs.

### See where things stand

| Command | What it does |
| --- | --- |
| `./aim status` | Milestones, open steps with their complexity and what they wait for, the agent working on each active step, owner checks, decisions. Also regenerates the plan files. `--all` shows finished steps too; `--complexity xs,s` filters |
| `./aim next` | Steps and checks that can start now (checks marked `← OWNER`, steps with their complexity), active steps with their agent, decisions waiting for you with the command to answer each, and what the others wait for. `--complexity m` shows only the ready steps of that size |
| `./aim runners` | The agent CLIs on this machine (`claude`, `codex`, `agy`): installed, missing or blocked by a sandbox, the model and provider each would use, and the routing table by complexity |
| `./aim show S13` | One step: state, milestone, dependencies, issues, PRs, chats, branch, the decisions it needs and its roadmap section. `./aim show C1` lists what you have to do for a check |
| `./aim log -n 3` | The latest handoffs with their "Next step" section |

Example of `./aim next` on 24 November 2026:

```
C1     Confirm the three Chat 38 choices of PR #156 (D38): same activity only; …  ← OWNER (manual check)

Active:
  ◆ S13    review: PR #156

Waiting:
  S13b   ← S13, C3
  S14    ← D16
  S15    ← AN6
  C2     ← S13
  C3     ← S13
```

### Start an agent on a step

```bash
./aim prompt S13b                    # Claude Code (default)
./aim prompt S13b --tool codex       # Codex
./aim prompt S13b --tool chatgpt     # inlines AGENTS.md and the last handoff, for tools without the repository
./aim prompt S13b --inline           # same inlining for any tool
```

The prompt carries the step section, the working protocol, the decisions the step depends on, the reading list and
the harness commands the agent must run. It is saved in `var/prompts/S13b-<tool>.md`. When the step is already in
progress the prompt tells the agent to continue from the handoff of the current chat instead of starting again:
use it to switch agents when one runs out of tokens.

### Start an agent from the terminal

```bash
./aim runners                                   # which CLIs are installed and which model each uses
./aim agent S13b                                # default runner (claude), interactive: the agent asks you
./aim agent S13b codex --model <name>           # another runner and model
./aim agent next agy --complexity xs,s          # the first ready step of that size
./aim agent S13b claude --auto                  # no confirmations: the agent opens the PR itself
./aim agent S13b codex --auto --headless        # no terminal UI either: output in var/logs/
./aim agent S13b claude --dry-run               # print the resolved command, claim nothing
./aim agent S13b codex -- --oss --local-provider ollama    # arguments after -- go to the CLI unchanged
```

`agent` claims the step with its worktree (`.worktrees/s13b`), writes the prompt and starts the runner inside the
worktree. The runner is `claude` (Claude Code), `codex` (Codex CLI) or `agy` (Antigravity CLI). It is chosen in this
order: the runner on the command line; the runner already working on a step in progress (a resume); the routing
table by the step's complexity; the default runner. `--model` always wins over the table. Models come from
`"agents"` in `tools/harness/config.json` (`"model": null` is the tool's own default). The first lines
name the step, runner, model, provider, whether it runs locally or in the cloud, the mode and the folder. Running it
again for the same runner resumes the step in the same chat. `--agent NAME` records another name than the runner's.

The routing table is `"routing"` in `config.json`; `./aim runners` prints it, and the second line of `./aim agent`
says which rule chose the runner (`# complexity L → claude (config.json "routing")`):

```json
"routing": {
  "XS": {"runner": "codex", "model": null, "args": []},
  "S": {"runner": "codex", "model": null, "args": []},
  "M": {"runner": "codex", "model": null, "args": []},
  "M-L": {"runner": "claude", "model": null, "args": []},
  "L": {"runner": "claude", "model": null, "args": []}
}
```

`model` overrides the runner's model for that size; `args` go to the CLI before the arguments after `--` (for
example `["--oss", "--local-provider", "ollama"]` sends small steps to a local Codex model). A size missing from the
table uses the default runner; `./aim selfcheck` rejects unknown sizes and runners.

| Mode | Claude Code | Codex | Antigravity | The agent… |
| --- | --- | --- | --- | --- |
| interactive (default) | the terminal UI | the terminal UI, workspace sandbox | `-i` | asks you before `./aim pr` |
| `--headless` | `-p`, `--permission-mode auto` | `exec`, workspace sandbox | `-p`, `--mode auto` | never pushes; ends with `./aim handoff` |
| `--auto` | `--permission-mode bypassPermissions` | `-a never`, workspace sandbox | `--dangerously-skip-permissions` | never asks; runs `./aim pr` itself |

`--auto` is RunPro's autonomous mode: Claude Code and Antigravity skip every permission prompt, Codex never asks for
approval inside its sandbox. Use it for well-specified steps; it always runs in the step's worktree, never merges,
and the prompt still forbids model API calls and live runs without your authorization and any decision of yours (the
agent proposes, blocks the step and stops). At the end `agent` warns when an unattended step is still in progress.

Every run is recorded in the shared git directory (`.git/aim-agents/<step>.json`): runner, model, provider, mode,
pid, start and exit. `./aim status`, `./aim next`, `./aim show` and `./aim watch` print for each active step
`running 12m: codex gpt-5 on openai (cloud), headless, pid …`, `no agent running (last: …, exited 0 3h ago)` or, when
an agent in an IDE or desktop app ran `./aim claim` itself, `session started …` with its session id. A run that
is not recorded is found in the process list; `ps` splits a quoted `--prompt "…"` into words, so there the harness
reads the step and the options before `--prompt` and ignores the rest: put the step and `--model` before `--prompt`.

### Publish the PR

```bash
./aim pr S13b             # from the step's worktree; the step is optional on its branch
./aim pr S13b --closes    # "Closes #125" instead of "Refs #125" for the step's issues
```

It refuses uncommitted changes, pushes the branch, opens the PR (title `S13b: …`, body with the step, its issues
and the handoff) or finds the open one, then runs `./aim review` with its number, commits `docs/plans` and pushes
again. When the handoff is not complete the PR stays open and the step in progress: fill the handoff, commit, run
`./aim pr` again.

### Follow the work live

```bash
./aim watch                  # refresh every 30 s; Ctrl-C to stop
./aim watch --interval 60
./aim watch --once           # one snapshot
```

It shows the milestones, the active steps **of every worktree** with the time of the last file change there (⚠
after 20 quiet minutes), the open PRs with their CI state, what waits for you (owner checks, proposals, also those
still on a branch), the steps ready for an agent, the agent processes on this machine and the tail of the latest
unattended log. On macOS it notifies you when a step goes to review or is blocked, a decision waits for you, an owner
check becomes ready or CI fails on a PR.

### Ask a question without changing anything

```bash
./aim ask "Which PR is waiting for me and why?"
./aim ask C1 "What exactly do I have to confirm?"
./aim ask S13b "Which files show the release views?" --tool codex
```

A read-only agent answers in Italian from the repository, the plan, the handoffs, GitHub and the running stack
(`curl` on 127.0.0.1 only). It cannot edit files, change git state, claim steps or call a model API. The answer is
saved in `var/logs/ask-…md`.

### Investigate a decision

```bash
./aim investigate "Where does the scenario input come from once it is independent of the AIM-PRO export?" \
  --blocks S14 --options "A: a scenario file in the course; B: a scenario API" --criteria "works with SE-AI"
```

It opens the next free `D<n>` (in this checkout and in every other worktree) with the question, writes a brief in `docs/plans/investigations/D<n>.md` (question,
context, options, criteria, empty Findings and Recommendation) and adds an investigation `I<n>` that an agent can
run (`./aim agent I1 …`). The blocked steps wait until you accept `D<n>`. The agent fills the brief with evidence,
runs `./aim propose D<n> "…" --why "…"` and publishes a PR; it never implements the choice. `propose`, `accept`
and `reject` keep the brief's first line (`Status: … · Investigation: … · Blocks: …`) in step with `decisions.json`.

### Worktrees and GitHub

```bash
./aim worktrees              # every worktree: branch, ahead/behind main, uncommitted changes, last change, claims
./aim worktrees --fetch      # fetch origin/main first
./aim issues                 # issues and PRs of the open steps, CI of open PRs, open PRs linked to no step
./aim issues --all           # also the finished steps
./aim issues --sync          # steps in review whose last PR is merged → done
```

`./aim status` and `./aim next` also list the claims and proposals that live only in other worktrees ("In other
worktrees (not on this branch yet)"). A step already finished here (done or skipped) and a decision already decided
here (accepted, rejected or superseded) are left out: the other worktree only holds an older copy.

### Decisions

```bash
./aim decisions                      # open and proposed
./aim decisions --all                # also accepted, rejected and superseded
./aim accept D39                     # accept the proposal as written
./aim accept D39 "final wording"     # accept with your own text
./aim reject D39 --why "reason"      # back to open (or rejected when it had no question)
```

`accept`, `reject`, `skip` and closing an owner check (`./aim done C1`) are yours. They ask for a confirmation in
your terminal and refuse to run without one, so an agent's tool call cannot run them by mistake; `--yes` skips the
question when you run them from a script or from the `!` prefix of a chat. An accepted decision that a step lists in
its `decisions` makes the step ready (`./aim accept` prints which).

### Owner checks

Checks C1… are steps for you: a confirmation, a live run you authorize, an agreement with the layout owner. They
have dependencies like steps and can block steps (S13b waits for C3). `./aim show C2` lists what to do;
`./aim done C2` closes it.

### Checks and milestones

```bash
./aim check baseline:quick   # selfcheck, aimpro.generate --check, OpenAPI --check, evaluation --check (seconds)
./aim check baseline         # + the full offline suite (about 8 minutes) + the front-end checks in apps/
./aim check baseline:apps    # front-end checks only
./aim check stack            # Keycloak 58080, studio 58000, Learner API 58002, learner app 58003 answer
./aim check M3               # milestone: steps and checks finished, then its check groups
./aim check S13b             # the step's verify commands (baseline:quick when it has none)
```

Python commands use the project's `.venv` (of the worktree, else of the main checkout), or `AIM_PYTHON` when set;
the first line of the output names it. A front-end check in a folder without `node_modules` (a fresh worktree) is not run: it
fails with the command to install them (`npm ci --ignore-scripts` in `apps/`). Commands run with telemetry off (`LANGFUSE_ENABLED=false` and the CrewAI variables of `config.json`) and never call a
model. `./aim check stack` only reads health URLs: it never starts or stops your stacks.

### Housekeeping

| Command | When |
| --- | --- |
| `./aim render` | After resolving a merge conflict in `STATUS.md`, `DECISIONS.md` or the roadmap blocks: regenerate them from the JSON files |
| `./aim render --check` | Fails when a generated file is out of date |
| `./aim selfcheck` | Validates `steps.json` and `decisions.json` (unknown ids, a missing `### Sxx — …` section for a step that is neither todo nor skipped, inconsistent states), checks that this guide documents every command and that the generated files are up to date. CI runs it |
| `./aim reset S13b` | Back to todo (a claim made by mistake) |
| `./aim skip S14` | Drop a step (owner) |

### Adding a step, an owner check or a milestone

```bash
./aim add M4 "A teacher-led course, released and used by a learner"
./aim add S16 "Teacher-authored course structure" --milestone M4 --decisions D40 --complexity L
./aim add S17 "The teacher's lesson material" --milestone M4 --depends S16 --decisions D41 --complexity L
./aim add C4 "Owner check: the course end to end" --milestone M4 --depends S20 \
  --todo "Open the course in the studio and the learner app; record the findings; ./aim done C4"
```

The kind comes from the id: `S…` is a step, `C…` an owner check, `M…` a milestone (a suffix such as `S17b` is
allowed; investigations `I…` come from `./aim investigate`). The command refuses an id that exists, a dependency or
a milestone that does not exist yet, an unknown decision and a complexity outside `XS`, `S`, `M`, `M-L`, `L`, so add
in dependency order: the milestone first, then the steps. Options:

| Option | For | Meaning |
| --- | --- | --- |
| `--milestone M4` | step, check | Adds the id to the milestone; a step also records it in its `milestone` field |
| `--depends S15,C3` | step, check | Steps or checks it waits for |
| `--decisions D40,D41` | step | Decisions that must be accepted first |
| `--complexity L` | step | Size for the routing table |
| `--phase 5`, `--depends-note "…"` | step | Role-plan phase (default `—`) and a note shown with the dependencies |
| `--after S16` | step, check | Position in `steps.json` (default: after the last `S…` step, before the investigations) |
| `--todo "a; b; c"` | check | What the owner does, one item per `;` (required) |
| `--steps S16,S17` | milestone | Existing steps and checks that belong to it |

The new item is `todo`; the generated files are rendered. Then write the step's `### Sxx — …` section in the roadmap
(Goal, Scope, Acceptance; the command reminds you when it is missing) and run `./aim selfcheck`. Optional `verify`
(shell commands that `./aim check Sxx` runs) is still added by hand in `steps.json`. Agents add items only when the
owner asks, in a PR.

### Agent skills

`.agents/skills/` holds four skills that any agent CLI can load (Claude Code reads them through the links in
`.claude/skills/`; `CLAUDE.md` imports `AGENTS.md`):

| Skill | Use |
| --- | --- |
| `aim-task` | One step end to end: claim, baseline, work, handoff, `./aim pr` |
| `aim-orchestrate` | Several steps in parallel: `./aim runners`, a conflict-free batch, routing by complexity, `./aim agent … --auto --headless`, PR audits |
| `aim-review` | A merge verdict on a step's PR: scope, handoff, `docs/plans`, acceptance, CI; never merges |
| `aim-triage` | A finding from a trial or a live run turned into an offline reproduction, a failing test and a fix |

## For agents

The rules are the roadmap's working protocol; these are the commands that carry them out.

1. **Start.** `./aim status`, `./aim log -n 3`, `./aim show <step>`. A step in review whose PR is merged is closed
   with `./aim done <step>` in your own PR. If your step waits for something, stop and tell the owner.
2. **Claim.** `./aim claim S13b --agent codex --worktree`. It creates `.worktrees/s13b` on a new branch
   `feat/s13b-…` from `origin/main`, marks the step in progress and gives this chat its number (the next free
   `chat-NN`, counting the handoff files and the chats recorded in `steps.json`, in this checkout and in every
   other worktree, so steps claimed in parallel from the same `main` and open PRs do not collide). `cd` into the worktree and run every later command there: the claim is recorded in the worktree's
   `steps.json` and reaches `main` with the step's PR.
3. **Baseline.** `./aim check baseline` before any change; report differences from the previous handoff.
4. **Decisions.** Never decide for the owner. A new open choice:
   `./aim propose "Option B: …" --question "Which …?" --why "…" --blocks S13b --agent codex` (it takes the next free
   `D` id, counting the decisions proposed in other worktrees too), then ask in chat and stop. A proposal for an existing open decision: `./aim propose D21 "…" --why "…"`.
   A blocked step: `./aim block S13b --reason "waits for D21"`.
5. **Stop at any time** (token limit, tool switch):
   `./aim handoff S13b --agent codex --done "what is finished" --next "the exact next action" --problems "…"`.
   The first call writes `docs/plans/handoffs/chat-NN.md` from the template; later calls append an update, so the
   next agent continues from the file. Commit before stopping.
6. **Finish.** Replace every `TODO(aim)` of the handoff with evidence (commands and results, commits, CI links),
   commit, then `./aim pr S13b --agent codex` (in `--auto` mode yourself; otherwise ask the owner first): it pushes,
   opens the PR and moves the step to review. By hand: publish the PR, then `./aim review S13b --pr 160 --agent
   codex` and commit `docs/plans`. Both refuse while the handoff misses a section or still has a placeholder.
   Commits and PRs carry no `Co-Authored-By` trailer and no "Generated with" line; use the `gh` CLI for GitHub.
7. **Investigations** (`I<n>`): the guidance is the brief in `docs/plans/investigations/`. Fill its Findings and
   Recommendation with evidence, `./aim propose D<n> "…" --why "…"`, then hand off and publish as for a step. Do not
   implement the choice.
8. **Never** edit `STATUS.md`, `DECISIONS.md` or the generated roadmap blocks by hand, and never run
   `./aim accept`, `./aim reject`, `./aim skip` or `./aim done C…`.

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| `./aim: no such file or directory` | You are not at the repository root or in a worktree. `cd /Users/juridirocco/development/py-prototype` |
| `./aim status` on `main` does not mark a step that an agent claimed | The claim lives on the step's branch until its PR is merged; `./aim status` lists it under "In other worktrees", and `./aim watch` shows it |
| `./aim agent` says the runner is not on `PATH` | `./aim runners`; install the CLI (`claude`, `codex` or `agy`) or use `./aim prompt` and paste the brief |
| `./aim runners` says `sandbox-blocked` | The CLI is installed but the current sandbox (an agent's command sandbox) cannot reach it: run `./aim agent` from your own terminal or outside the sandbox |
| `./aim status` says an active step has `no agent running` | The agent exited or the session ended: read the step's handoff and log, then `./aim agent <step>` to resume or `./aim reset <step>` |
| `./aim issues` fails | `gh` is missing or not signed in: `gh auth status` |
| Merge conflict in `STATUS.md`, `DECISIONS.md` or the roadmap | Resolve `steps.json` and `decisions.json` (the sources), then `./aim render` |
| `./aim review` refuses | The handoff misses a section or has `TODO(aim)` left: the message lists them |
| `… is the owner's action` | `accept`, `reject`, `skip`, `done C…` need the owner's terminal (or `--yes`) |
| `./aim selfcheck` fails in CI | Run it locally; it names each problem |
