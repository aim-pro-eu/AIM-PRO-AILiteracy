---
name: aim-task
description: Work on one AIM-PRO roadmap step end to end with the ./aim harness. Use when asked to "take the next step", "work on S13b", continue a step from its handoff, or carry an investigation I<n>.
---

1. `./aim status`, `./aim log -n 3`. If the user named a step, use it; otherwise `./aim next` (`--complexity` to filter). Then `./aim show <step>`. If the step waits for a step, a check or a decision, stop and tell the owner.
2. `./aim claim <step> --agent <your-tool-name> --worktree`, `cd` into `.worktrees/<step>` and work only there. `./aim prompt <step>` prints the full brief (step section, working protocol, decisions). Use the `gh` CLI for issues and PRs, not a connector.
3. `./aim check baseline` before any change; note differences from the previous handoff.
4. Plan in a few steps; tests first. Synthetic data only. Never call a model API or start a live run without the owner's explicit authorization, and never edit the AIM-PRO/jjodel exports or the ALM metamodel.
5. A choice that belongs to the owner: `./aim propose …`, `./aim block <step> --reason "…"`, ask in chat (in Italian), stop.
6. Commit small and often with an imperative summary and no `Co-Authored-By` trailer or "Generated with" line. Keep the PR to this step; open a GitHub issue (`gh issue create`) for anything else you find.
7. Before stopping for any reason: `./aim handoff <step> --agent <name> --done "…" --next "…"`. To finish, replace every `TODO(aim)` with evidence, commit, ask the owner, then `./aim pr <step> --agent <name>` and report the PR link. To hand the step to another CLI agent: `./aim agent <step> claude|codex|agy`.
8. Investigations (`I<n>`): fill the brief in `docs/plans/investigations/` and end with `./aim propose D<n> "…" --why "…"`; never implement the choice.
