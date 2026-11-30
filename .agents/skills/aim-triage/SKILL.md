---
name: aim-triage
description: Triage an AIM-PRO finding from an owner trial, a case study or a live run (an issue such as the SE-AI findings) into an offline reproduction with synthetic data, a failing test, a verified fix and a record in the handoff. Use when asked to triage a finding, reproduce a bug seen in a trial, or turn a live-run observation into a test.
---

1. Read the finding (`gh issue view <N>`) and what it points to: the trial notes, the case study under `examples/`, logs, job records. Never guess the behaviour: when evidence or reproduction details are missing, ask on the issue (`gh issue comment <N>`) and stop.
2. Find or create the step that owns it (`./aim show <step>`); claim it with its worktree, or work on the branch of the step already in progress. A finding without a step: tell the owner and propose one, do not add steps yourself.
3. Reproduce offline with synthetic data: a fixture or seed under the tests, never real learner data, never a model call (use the fake or recorded model responses the tests already use). A finding that only a live run shows: describe the run the owner should authorize and stop.
4. Write a failing test first that shows the exact wrong behaviour (API, store, job or app test).
5. Fix it minimally; run the step's checks (`./aim check <step>`, then `./aim check baseline:quick`) until green.
6. Record it in the step's handoff: the finding, the test that reproduces it, the fix, and what still needs a live run. Commit with an imperative summary that names the issue (`(#<N>)`) and no `Co-Authored-By` trailer. Ask the owner before `./aim pr` unless you run in `--auto` mode.
