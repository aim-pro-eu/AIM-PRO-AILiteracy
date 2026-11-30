# Language conventions

Use English for all code, comments, prompts, messages, tests and documentation.
Use English for GitHub content, including issues, pull requests and commit messages.
Use Italian when chatting with the repository owner.

# Roadmap harness

The prototype roadmap is run with `./aim` (guide: `docs/plans/harness-guide.md`, section "For agents").

- Start of every chat: `./aim status`, `./aim log -n 3`, `./aim show <step>`; then
  `./aim claim <step> --agent <your-tool-name> --worktree` and work in the worktree it creates.
- Before you stop, always: `./aim handoff <step> --agent <name> --done "…" --next "…"`. When the handoff has no
  `TODO(aim)` left and everything is committed: `./aim pr <step> --agent <name>` (it pushes, opens the PR and runs
  `./aim review`). Ask the owner before `./aim pr` unless you were started with `./aim agent … --auto`.
- Never merge a PR. Never call a model API or start a live run without the owner's explicit authorization,
  in every mode; use synthetic data only.
- Never decide for the owner: record a choice with `./aim propose`, ask, stop. Never run `./aim accept`,
  `./aim reject`, `./aim skip` or close an owner check (`C…`).
- Investigations (`I<n>`): fill the brief in `docs/plans/investigations/` with evidence and end with
  `./aim propose D<n>`; never implement the choice before the owner accepts it.
- Never edit `docs/plans/STATUS.md`, `docs/plans/DECISIONS.md` or the generated blocks of the roadmap by hand;
  change `docs/plans/steps.json` and `docs/plans/decisions.json` only through `./aim`.
- If you change `tools/harness/aim.py`, update `docs/plans/harness-guide.md` in the same commit and run
  `./aim selfcheck`.
- Skills for this workflow live in `.agents/skills/` (linked from `.claude/skills/`): `aim-task` (one step end to
  end), `aim-orchestrate` (several agents in parallel), `aim-review` (a PR verdict), `aim-triage` (a finding from a
  trial or a live run turned into a failing test and a fix).

# Commits and pull requests

- Commits and pull requests are the owner's: no `Co-Authored-By` trailers and no "Generated with" lines, in
  commit messages and in PR descriptions.
- Use the `gh` CLI for GitHub (issues, PRs, CI), not a GitHub connector or MCP tool.
