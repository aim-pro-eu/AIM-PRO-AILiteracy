# Chat 43 handoff — S13c Guided practice with real agents: the coach and the Teacher answer from the activities the teacher allows

Date: 30 December 2026. Base: `main` at `d7345d8`. Agent: claude.
Step: **S13c** of the [prototype roadmap](../prototype-roadmap.md). Issues: [#188](https://github.com/aim-pro-eu/AIM-PRO-AILiteracy/issues/188)
(the step), [#161](https://github.com/aim-pro-eu/AIM-PRO-AILiteracy/issues/161),
[#162](https://github.com/aim-pro-eu/AIM-PRO-AILiteracy/issues/162),
[#170](https://github.com/aim-pro-eu/AIM-PRO-AILiteracy/issues/170); decision D45 (accepted).
Branch `feat/s13c-guided-practice-with-real`.

## Summary

The coach and the Teacher now answer from any activity whose help the teacher turned on, through the D39 direct plan
and through the Lead (#161). The teacher chooses the help per activity on the build page, as a reviewed proposal
that the release freezes (D45, existing ALM 1.0 fields only). The runtime refuses a help that is off with a fixed
answer and no model call, and the learner app offers only the helps that are on. A refused plan keeps its reason in
the answer and the job, and the learner app says the question was refused (#162). `examples/se-ai/stack.sh` starts
the learner side and the README scripts the M3 run (#170). Everything was checked offline with synthetic data; no
model was called. The live check C2 is the owner's.

## Baseline verified before any change

- `./aim status`, `./aim log -n 3`, `./aim show S13c`: S13c was claimed by claude in chat 43, depends on S13
  (done) and D45 (accepted), and there was no earlier chat-43 handoff.
- `cd apps && npm ci --ignore-scripts` with Node 26.13.1 on `PATH`, then `CREWAI_STORAGE_DIR="$PWD/var/crewai"
  ./aim check baseline`: all 10 checks passed (harness selfcheck, AIM-PRO contracts, OpenAPI snapshots, evaluation,
  Python offline suite in 501 s, npm check:client, typecheck, test, build, check:bundle). Log
  `var/s13c-baseline-before.log` (ignored by git).
- #161 reproduced before the fix: `tests/test_question_context.py` was written first and run on the unchanged code.
  6 failures (log `var/s13c-161-before.log`): the D39 direct plan gave up for the coach and the Teacher from a
  `PRACTICE` and from an `ASSESS` activity (4), and the Lead path ended in FAILURE (2). `authorize_plan` gave
  "Activity intent does not match task" for all four role and activity pairs, and "Plan omits a requested
  activity" once the activity was dropped, as in jobs 7–9 of the live run.

## What was built

| Commit | What |
| --- | --- |
| `8b81555` | #161: `authorize_plan` (`learning/planning.py`) admits a requested activity whatever its intent: it is the question's context, the activity the learner asks from. Other activities keep the intent rule. D39's `direct_plan` no longer gives up on the mismatch. The Lead's prompt (`agent_system/orchestrator.py`) says the same, and `build_brief` (`learning/outputs.py`) tells the worker never to complete, solve or assess such an activity for the learner |
| `c20b505` | D45 in the core. `learning/help.py`: one `RuleDefinition` `learner-help:<design id>` per design, named by the project manifest field `learner_help`, so the project's `DomainModel` reaches it and the release closure freezes it. `inputs` lists the activities in course order and `condition` maps each to its helps; the other fields are fixed texts. Defaults: both helps, none on `ASSESS`. `LearningService.request` refuses a help that is off with `HELP_OFF` before any planning: no model call, and nothing is recorded. The course view gives each activity its `helps`. A second cause of #161 is fixed here: deliveries had no `SOCRATIC` runtime worker at all, so `RUNTIME_WORKERS` gains `reasoning-questioner` and the import adds the roles of the helps that are on |
| `dbfaf50` | #162: a plan refused by `authorize_plan` returns FAILURE with the finding `PLAN_REFUSED` and its reason. The learner request job records `Plan refused: <reason>` as its detail |
| `d0545c1` | Authoring API: `GET /contexts/{context_id}/projects/{project_id}/learner-help` (the activities with the choice or the defaults) and `POST /contexts/{context_id}/learner-help` (the choice as a project revision, reviewed). OpenAPI snapshots and the generated TS clients are regenerated |
| `2168547` | Studio: the build page's step "9. Help for students" (the release becomes step 10) lists the activities when asked, with the coach and the Teacher per activity, and proposes the choice; the review page describes the proposal ("Help for students on each activity"). Learner app: only the helps that are on are offered (both, coach only, Teacher only, none), and a refused question or a help that is off is said in words, not "ask again in a moment" |
| `c652e0c` | The seed turns both helps on for its assessed activity through the production command, so the browser test still asks both there |
| `1d7afa9` | #170: `stack.sh` checks ports 58000–58003 before writing any state. It starts the Learner API (client `alm-learner-api`, the same state, identity map and course-code secret), the learner app, and the studio with `VITE_ALM_LEARNER_APP_URL=http://127.0.0.1:58003/learn`. `--no-worker` checks the stack without calling a model. The README scripts the M3 run (step 9 help, opening, course code, join, practice, progress, the policy downloaded before "Apply the change", three browser sessions, `~/.alm-dev.env`) and records the second run with its job times and findings |
| `f6373ef` | Browser tests: the help proposal is read in words; the review "Reason" label is matched exactly, because the delivery's new `reasoning-questioner` region also matched it |
| `a03ebed` | `docs/architecture/role-applications.md`: the help per activity in the studio and the learner app; `releases.md` (in `c20b505`) says where the choice lives in ALM |
| `9f93d96`, `0b382a6` | Two tests that encoded the old behaviour: the delivery's workers now include the coach, and the D39 direct plan answers from an activity of another intent |

No ALM metamodel change, no AIM-PRO or jjodel export touched, so nothing goes back to the owner for ALM.

## Verification

Python checks use `/Users/juridirocco/development/py-prototype/.venv/bin/python` with
`CREWAI_STORAGE_DIR="$PWD/var/crewai"` and telemetry off; front-end checks use Node 26.13.1. The browser tests and
the stack check used a throwaway Keycloak (`docker compose -p aim-s13c -f compose.identity.yml`) with freshly drawn
secrets kept in the ignored `var/s13c-secrets/`. Logs are in the ignored `var/`.

| Command | Result |
| --- | --- |
| `python -m unittest tests.test_question_context` | before the fix 6 failures (`var/s13c-161-before.log`); after it OK |
| `python -m unittest tests.test_learner_help` | 6 tests OK (3 skipped: the PostgreSQL variants). Defaults, the reviewed choice, every activity once in order, the release freezing it, the import's `reasoning-questioner`, the course view's `helps`, `HELP_OFF` with no orchestrator call and nothing recorded, and a help that is on answered by the direct plan with the real registry |
| `python -m unittest tests.services.test_authoring_cycle_api tests.services.test_api_openapi` | 13 OK |
| `cd apps && npx vitest run --project studio` | 153 passed |
| `cd apps && npx vitest run --project learner` | 39 passed |
| `cd apps && npx playwright test -c e2e/playwright.config.ts` | first 22 passed and 2 failed (the new help proposal in the seed: the teacher views' list of kinds, and the ambiguous "Reason" label), fixed in `f6373ef`; then **24 passed** (1.2 min), log `var/s13c-browser.log` |
| `ALM_SE_AI_STATE=<scratch> examples/se-ai/stack.sh --no-worker` | all four ports answered (`./aim check stack`: Keycloak realm, studio, Learner API, learner app all 200; the studio serves its join link to `http://127.0.0.1:58003/learn`); no worker, no job, no model call. A second start with port 58000 in use stopped with exit 2 before writing any state. SIGINT to the process group stopped all four processes |
| `./aim check baseline` (first run after the code, at `c652e0c`) | Python suite: 2 failures, both tests that encoded the old behaviour: the delivery's workers without the coach (`tests/test_runtime_assessor.py`) and the D39 Lead path on a PRACTICE activity (`tests/test_learning_acceptance.py`). Fixed in `9f93d96` and `0b382a6`; log `var/s13c-baseline-mid.log` |
| `./aim check baseline` (at `0b382a6`) | 1 failure: `test_the_repository_plan_passes_selfcheck`, because `STATUS.md` was out of date after this handoff's title was edited; `./aim render`, committed in `89c9064`. Log `var/s13c-baseline-after-1.log` |
| `./aim check baseline` (at `89c9064`) | **all 10 checks passed**: harness selfcheck, AIM-PRO contracts, OpenAPI snapshots, evaluation, Python offline suite (exit 0, 758 s), npm check:client, typecheck, test, build, check:bundle. Log `var/s13c-baseline-after.log` |

No model API was called and no live run was started; synthetic data only. CI and the PR review: not verified yet
(no PR opened; `./aim pr` waits for the owner).

## Findings

- The second cause of #161 (no `SOCRATIC` runtime worker in any delivery) was found and fixed within the step: the
  synthetic worker answers every role, which is why no test caught it.
- `stack.sh` stops with SIGINT (Ctrl-C reaches the whole process group). A SIGTERM sent to the script alone waits
  for the studio's Vite in the foreground; this is not a problem for the interactive use it is written for.
- No other finding outside the step.

## Open decisions

None. D45 was accepted before the step; the ALM location chosen (a `RuleDefinition` with existing fields) needed no
ALM change.

## Next step

The owner reads the PR. After the merge, the owner runs check C2 live (authorization needed, Anthropic
`claude-sonnet-4-6`) with `examples/se-ai/stack.sh` and the README's M3 script, on this step only: the coach and the
Teacher from an assessed activity whose helps are on, and a question refused in words where they are off.
