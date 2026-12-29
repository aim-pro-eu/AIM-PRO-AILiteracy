# Chat 40 handoff — I2 Investigate D41: How does a teacher's own lesson material (slides, handouts, not

Date: 29 December 2026. Base: `main` at `7ccbca3`. Agent: claude.
Step: **I2** of the [prototype roadmap](../prototype-roadmap.md). Issues: none.
Branch `feat/i2-investigate-d41-how-does`.

## Summary

D41 brief filled with findings F1-F10 (code, docs, an offline experiment with synthetic documents) and the recommendation; D41 proposed as option C (the flag is the binding's scope, two levels, per-lesson excerpts, no search, no WP3)

## Baseline verified before any change

Start of the chat (29 Dec 2026, worktree `.worktrees/i2`, branch at `origin/main` `7ccbca3`, only the claim
uncommitted in `docs/plans/steps.json` and `docs/plans/STATUS.md`; no `chat-39.md` existed, nothing to resume):

- `./aim status`, `./aim log -n 3`, `./aim show I2`: I2 in progress (claude, since 2026-12-29 19:08); latest handoff
  chat-38. Both `status` and `show` end with `unknown option -P (./aim help)` (finding 1).
- `gh pr list --state open`: only #173 (I1, opened by the parallel worker).
- `./aim check baseline` started before any change: harness selfcheck, AIM-PRO contracts, OpenAPI snapshots and
  evaluation passed (exit 0); the run was stopped by the 10-minute limit of a background command while the
  offline suite was still running (three suites ran at the same time for I1-I3). It was run again in full
  afterwards (see Verification); the branch changes documents only.

## What was built

Documents only; no code, no test, nothing under `examples/`.

- `docs/plans/investigations/D41.md`: findings F1-F10 with file:line evidence and the recommendation (commit
  `58a48de`), status line "proposed (option C)" (`c38c816`).
- `./aim propose D41 "Option C. …" --why "…" --question "…" --blocks S17,S17b --agent claude` (commit `48adaca`):
  updates `docs/plans/decisions.json`, `DECISIONS.md`, `STATUS.md` and the roadmap's generated decision table.
- Throwaway experiment in `$TMPDIR/aim-i2` (not committed): `scripts/make_docs.py` writes the synthetic material of
  the shared outline (biology handouts for lessons 1 and 3, slide notes for lesson 4, the excerpt marked as a
  copyrighted textbook chapter; software engineering notes for lesson 1 and the exercise sheet for lesson 4) plus
  five files to refuse; `scripts/experiment.py` extracts text with the standard library, cuts excerpts, builds the
  repository's `CorpusEvidence` and checks `CorpusCitation` admissibility and two policy scopes. Output quoted in
  the brief, F6. No network, no model call.

## Verification

- `python -I $TMPDIR/aim-i2/scripts/experiment.py .worktrees/i2 $TMPDIR/aim-i2/docs`: 6 materials read, 5 files
  refused with fixed messages; the excluded marker is absent from the serialized evidence (`False`); the allowed
  citation is admissible (`True`), the excluded one is not (`False`); learners-only scope: learner `True`, worker
  `False`.
- `./aim check baseline` (full, after the commits): harness selfcheck, AIM-PRO contracts, OpenAPI snapshots,
  evaluation ✓; Python offline suite ✓ (exit 0, 732 s); the five npm checks were not run (no `node_modules` in the
  new worktree).
- `cd apps && npm ci --ignore-scripts`, then `./aim check baseline:apps`: check:client, typecheck, test, build,
  check:bundle ✓ (exit 0).
- The brief has no placeholder left (`grep -c` for the harness placeholder → 0).
- Not verified: PDF extraction (no library installed); the exclusion through the real orchestrator (reproduced
  with `scope_allows`, F6); the EU directive's wording (EUR-Lex answered HTTP 202 with an empty body).

## Findings

1. **Harness: `./aim status` and `./aim show` exit with `unknown option -P`** while `./aim agent … --auto
   --headless --prompt "…"` workers run. The Agents section reads live processes with `ps -eo command`
   (`tools/harness/aim.py:1536`) and parses their argv with `parse_agent_args`, which calls `sys.exit` on any
   token starting with `-` (`aim.py:1659-1660`); the prompt text, split by `ps`, contains such tokens. Out of scope
   here; a fix would make the parser tolerant there (and update the harness guide).
2. **Harness: the three parallel investigations all got chat number 39.** I1 (`origin/feat/i1-investigate-d40-how-does`,
   PR #173), I2 (this branch) and I3 (`.worktrees/i3`) each claimed from `origin/main` and each wrote
   `docs/plans/handoffs/chat-39.md`; the second and third PR to merge will conflict on that file and on
   `current_chat`. Resolved by the orchestrator when `main` was merged after #173: I1 keeps chat 39, this handoff
   is chat 40 (`steps.json` `chats` and `current_chat` of I2 set to 40), I3 is chat 41.
3. For S17 (recorded in the brief, F3): the delivery import puts every binding in one scope and refuses a
   resource that is neither generated nor a WP3 entry (`learning/releases.py:427`, `:433-436`), and the runtime's
   only text source is the search (`agent_system/orchestrator.py:231`); a teacher's material bound today would be
   shown to the learner but never found by a worker.

## Open decisions

- **D41 proposed** (option C), blocks S17 and S17b. Question to the owner: accept option C with the flag as the
  binding's scope, two levels only, and an excluded material still visible to learners through a learners-only
  scope? And for PDF: refuse it in S17 (the teacher exports to DOCX or text), or pin `pypdf` in
  `requirements.txt` and read only a PDF's text layer?
- D41 depends on D40 for how a material is attached to a lesson.

## Next step

The owner answers D41 (./aim accept D41 or ./aim reject D41) and the PDF question; then S17 once D40 and S16 allow it
