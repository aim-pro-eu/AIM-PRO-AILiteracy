---
name: aim-review
description: Review an open AIM-PRO pull request or step branch against the roadmap step, its handoff, the working protocol and the repository rules, without merging. Use when asked to review a PR, audit an agent's branch, or prepare a merge verdict.
---

1. Read the PR and the step with the `gh` CLI and the harness: `gh pr view <PR> --json number,title,body,headRefName,commits,files`, `gh pr diff <PR>`, `gh pr checks <PR>`, `./aim show <step>`, and the handoff `docs/plans/handoffs/chat-NN.md` on the PR branch.
2. Scope and hygiene:
   - One step = one branch (`feat/<step>-…`) = one PR whose title starts with the step id; the PR refers to the step's issues.
   - No unrelated edits; commit messages and the PR body carry no `Co-Authored-By` trailer and no "Generated with" line.
   - `docs/plans` is consistent: the step is `review` with the PR number, `STATUS.md`, `DECISIONS.md` and the roadmap blocks are regenerated (`./aim render --check`), never edited by hand.
3. Handoff: every section filled, no `TODO(aim)`, the baseline and verification sections show the commands and their results; open decisions are recorded with `./aim propose`, never decided by the agent.
4. Repository rules (`AGENTS.md`): English in code, docs and GitHub; synthetic data only; no model API calls or live runs without the owner's authorization; the AIM-PRO/jjodel exports and the ALM metamodel untouched; a change to `tools/harness/aim.py` updates `docs/plans/harness-guide.md` in the same commit.
5. Acceptance: compare the diff with the step's acceptance list in the roadmap section and the decisions it depends on; read the new tests and check that they prove the acceptance rather than a happy path.
6. Quality gates: CI green (`gh pr checks`); in the step's worktree, `./aim check baseline:quick` (and `./aim check baseline` for larger changes).
7. Verdict: `READY TO MERGE` or `CHANGES NEEDED`, with file and line references for each finding. Never run `gh pr merge`: merging is the owner's.
