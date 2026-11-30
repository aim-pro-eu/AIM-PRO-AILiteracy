---
name: aim-orchestrate
description: Orchestrate parallel AIM-PRO roadmap steps across Claude Code, Codex and Antigravity CLI workers with ./aim agent, complexity-based routing, step worktrees and PR audits. Use when asked to act as orchestrator, dispatch parallel steps, or coordinate several agents on the roadmap.
---

1. **Survey the runners and the board.**
   - `./aim runners` lists `claude`, `codex` and `agy` as installed, `sandbox-blocked` or missing; treat every installed runner (also `sandbox-blocked`) as available and run `./aim agent` outside your command sandbox when needed. Check a local provider (`ollama list`) before routing to it. Never dispatch to a missing runner.
   - `./aim status`, `./aim next`, `./aim watch --once` and `./aim worktrees`: ready steps with their complexity, active steps with their agent line, open PRs and CI, decisions and owner checks waiting for the owner. Use the `gh` CLI for GitHub.
   - Report stale active steps (`no agent running`, no open PR, no blocked reason) to the owner before resetting or reassigning them.
2. **Audit open PRs** with the `aim-review` skill so the owner gets merge verdicts with the new work.
3. **Pick a conflict-free batch**: at most 2–3 ready steps that do not depend on each other and touch disjoint areas (for example one step in `services/` or `learning/` and one in `apps/`; never two steps on the same app pages). Steps that need the owner or the layout owner (owner checks, an open decision) are never dispatched.
4. **Route by complexity** (`complexity` in `docs/plans/steps.json`):
   - `XS` / `S`: a fast or local runner (`./aim agent <step> codex --auto --headless -- --oss --local-provider ollama`, or `./aim agent <step> agy --model flash --auto --headless`).
   - `M`: a standard cloud runner (`./aim agent <step> codex --auto --headless` or `./aim agent <step> agy --auto --headless`).
   - `M-L` / `L`, or a step that changes the store, the APIs' contracts or the assessment rules: a frontier runner (`./aim agent <step> claude --auto --headless`, or codex/agy with high effort).
   - `--dry-run` first to check the resolved model, provider and folder.
5. **Dispatch** each `./aim agent <step> … --auto --headless` in the background and wait for its completion notice instead of polling with `sleep`. Each worker runs in `.worktrees/<step>`, passes the step's checks, commits without trailers and opens its PR with `./aim pr`, or proposes, blocks and hands off.
6. **Audit and report.** When workers exit: `./aim status`; read the handoff and `var/logs/<step>-…log` of any step that stopped without a PR; run `aim-review` on every new PR. Never run `gh pr merge`. Report to the owner in Italian: PRs `READY TO MERGE`, `CHANGES NEEDED` with findings, proposals and blocked steps that wait for the owner. Remove merged worktrees with `git worktree remove .worktrees/<step>` only after the merge.
