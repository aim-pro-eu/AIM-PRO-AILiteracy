# SE-AI: Software Engineering with AI literacy (case study)

A small AIM-PRO course model to test, in the studio and the learner app and in about an hour, everything the prototype
does at M3: from the uploaded model to guided practice and a reviewed evaluation of a learner's attempt. Authored proposal: durations, rubrics and
rules are design choices, not an official syllabus. Synthetic data only.

Owner decisions of 17 November 2026: Anthropic for every agent (live run authorized for this case study), 8 units,
the owner drives the studio, sources from the current WP3 corpus.

## The model

`build.py` writes `SE-AI.megamodel.json` from the unchanged 4 November 2026 metamodels
(`docs/resources/aimpro-megamodel-2026-11-04.json`, read only) and checks it (`aimpro.audit`, scenario conformance,
no transport conversion); `validation.json` records the result.

| Model | Content |
| --- | --- |
| `SE_AI_Competencies` | SE01–SE05 (requirements, design, testing, review and maintenance, responsible delivery), authored; D05, D08, D10, D16, R27 copied from `elena_usecase_competencies` with new ids (vocabulary case corrected, recorded) |
| `SE_AI_Resources` | AI-use policy, TaskBoard project brief, four module briefs, four formative rubrics |
| `SE_AI_iSQD` | one HE scenario, persona and task; 8 learning targets (2 per module), each with one strategy and two activities |
| `SE_AI_Assessment` | a domain with four competency clusters (sequence M1→M4) and a formative blueprint with four rubric tasks |

| Module | Targets | Case |
| --- | --- | --- |
| M1 Requirements with AI critique | Familiarization, CollaborativeDesign | user stories for TaskBoard; reject invented features and personal data |
| M2 Design and modelling decisions | CollaborativeDesign, ReflectivePractice | components vs an AI-proposed god class |
| M3 Testing AI-generated code | ReflectivePractice, AuthenticExperience | generated tests that repeat the code's off-by-one error |
| M4 Code review, maintenance and responsible delivery | CollaborativeDesign, AuthenticExperience | a pull request mixing refactoring and a behaviour change |

Eight targets give about eight syllabus units, so every generator writes one block of units.

```sh
.venv/bin/python examples/se-ai/build.py
```

`SE-AI.jjodel` is the same content as a native jjodel project (Dashboard → File → Import Project). It is built as
`examples/lpo-ai/build_native.cjs` builds LPO-AI: from the same native template (`AIM Pro (4).jjodel`, SHA-256
recorded in `native-validation.json`), read only for the built-in views, primitives and record shapes, with none of
its user records. The checks cover every object and value and the compressed round trip; no import into the jjodel
UI has been run.

```sh
node examples/se-ai/build_native.cjs /path/to/native-template.jjodel /path/to/async-lz-string
```

## Before the test (about 5 minutes, outside the hour)

1. The code of S13c (#188): merged into `main`, or its branch checked out.
2. Keycloak restarted, so that it imports the realm with `dev-assessor`, `dev-learner` and the learner app's client:
   `docker compose -f compose.identity.yml up -d --force-recreate --wait` (same passwords as before; they are in
   `~/.alm-dev.env` if you keep them there: `source ~/.alm-dev.env` first).
3. The WP3 corpus running (`py-prototype-wp3-postgres-1`), `ANTHROPIC_API_KEY` in `.env`.
4. Ports 58000–58003 free; the script checks them before it writes any state. Start the stack:
   `examples/se-ai/stack.sh` (new state in `/tmp/alm-se-ai`; `--keep` continues an existing one). It starts the
   Authoring API (58001), the Learner API (58002, client `alm-learner-api`, same state, identity map and
   course-code secret), the worker `live_worker.py` (every agent on the `anthropic` profile, `claude-sonnet-4-6`, in
   that process only), the learner app (58003) and the studio (58000), built with
   `VITE_ALM_LEARNER_APP_URL=http://127.0.0.1:58003/learn` so that its join link opens the learner app. Logs in the
   state: `api.log`, `learner-api.log`, `worker.log`, `learner-app.log`. `stack.sh --no-worker` starts everything
   but the worker: no job runs and no model is called (a check of the stack).
5. Three browser sessions, one per person: `dev-admin` (the teacher and administrator), `dev-assessor` and
   `dev-learner`. Private windows of one browser share their cookies: use separate browsers or browser profiles.

## The test, step by step

Times are estimates; model steps depend on the provider. The course ids below are suggestions.

| # | Who | Step (labels of the studio and the learner app) | Expected | Time |
| --- | --- | --- | --- | --- |
| 1 | dev-admin | Home → "Create a course": `se-ai` | the build page | 1 |
| 2 | dev-admin | "1. Upload the AIM-PRO model": `SE-AI.megamodel.json`, scenario `SE_AI_iSQD`, catalogue `SE_AI_Competencies` | accepted, "The scenario fits the course model", 55 objects | 1 |
| 3 | dev-admin | "2. Prepare the sources": search scope `wp3`, two or three queries (e.g. "evaluating AI generated output", "privacy personal data prompts", "human oversight of AI") | excerpts found; pick 3–5, give purpose and limits; prepare; "Accept these sources" | 5 |
| 4 | dev-admin | "3. Draft the syllabus with the Curator" on the accepted sources | job proposed; the syllabus in words, about 8 units; the SE part without SE sources is reported as a gap | 4–6 |
| 5 | dev-admin | Optional: request a revision with a reason, then "Ask the Curator for a revised syllabus"; or "Edit this syllabus yourself" | a revised proposal compared with the first | (+5) |
| 6 | dev-admin | Approve and apply the syllabus; "4. Initialize the project" → "Propose the project" (any project id), approve and apply | the course page shows the structure | 2 |
| 7 | dev-admin | "5. Assessments with the Evaluator" → "Ask the Evaluator" (requirements optional, see below); when the job is proposed, review the rubrics and assessments, approve, apply. No rubric exists before the job ends | one block, then the final review | 6–8 |
| 8 | dev-admin | "Ask the Teacher"; approve and apply it **before** "Ask the Trainer"; review, approve, apply | one block each | 12–15 |
| 9 | dev-admin | "8. Completion rules" → "Propose the completion rules", approve, apply | a rule on every part | 1 |
| 10 | dev-admin | "9. Help for students" → "Show the activities": both helps are on everywhere except on assessed activities. Turn "Socratic coach" and "Teacher" on for the assessed activity of M1 (and any other you want to ask from), "Propose this help", follow "Review the proposed help", approve, apply (D45) | the review lists every activity with its help | 2 |
| 11 | dev-admin | "10. Release" → "Propose the release", approve, apply; inspect it from the course page | no problems listed | 2 |
| 12 | dev-admin | Release page → "Create the delivery course" with a **new** id, `se-ai-delivery` (not `se-ai`: #132); keep every proposed resource; "Propose the import"; follow "Review the import" (above the policy preview); **before** "Apply the change", "Download the preview as …" (#169: it cannot be downloaded after); the decision is at the end of the page (#134); approve, then "Apply the change" at the top | the course is unavailable until the policy is installed | 3 |
| 13 | operator | Move the downloaded preview file unchanged into `/tmp/alm-se-ai/policies/` | "Try again": the delivery course opens again | 1 |
| 14 | dev-admin | Course page → "Members of this course": add `assessor` as Assessor, approve and apply. One proposal at a time: a second one made before the first is applied goes stale (#133) | a new member | 2 |
| 15 | dev-admin | Course page → "Propose activation" once (#133), follow "Review the activation", approve, apply | Status Active, Mode Learning | 1 |
| 16 | dev-admin | Members page → "Students": "Propose opening the course to students", follow "Review the opening", approve, apply; then "Create a code" (S12b). Copy the "Join link" | the course code and its join link to `127.0.0.1:58003/learn` | 2 |
| 17 | dev-learner | Open the join link in the learner's own browser, sign in, "Join the course" | the course in "My courses" | 1 |
| 18 | dev-learner | The course → the assessed activity of M1 → "Work on this activity": "Ask the coach", then "Ask the Teacher instead" and confirm the switch; on an activity whose help is off, no ask button is shown. "Submit the attempt", "Yes, submit it" | the coach's question, the Teacher's explanation, the attempt listed | 3–5 |
| 19 | dev-assessor | Course `se-ai-delivery` → "Evaluate the students' submitted attempts"; choose Formative (or Formal); "Ask the assessor agent for a draft" | "The draft evaluation is ready" | 1–2 |
| 20 | dev-assessor | "Read the draft evaluation": agent, mode, response, each criterion with level and reason, result; approve and apply | applied; the attempt shows "Already evaluated" | 2 |
| 21 | dev-learner | "My progress in this course" | the evaluation, the learning state that followed and the questions | 1 |

About 50–60 minutes without step 5. `attempt.py --state /tmp/alm-se-ai --context se-ai-delivery` still submits an
attempt from the command line (a dev-only stand-in for step 18). What to note for the review: times per job (`worker.log`), the review agent's
judgments ("How the review agent judged the drafts"), anything unclear in the studio, and whether the draft
evaluation's levels and reasons fit the response.

Optional requirements used in the first run (they are passed to the agent as written):

- Evaluator: "Write one formative assessment per syllabus unit, with an analytic rubric of three or four criteria." /
  "Assess both the software engineering work and the critical use of AI: what the student accepted, rejected or
  changed, and why." / "Use only synthetic data in every task: no real people, e-mail addresses or personal data."
- Teacher: "Use TaskBoard as the running example and show at least one AI output the student must check, correct or
  reject."
- Trainer: "Each exercise asks the student to record what they accepted, rejected or changed from the AI, and why."

## First run (17 November 2026)

The owner ran the script in the studio on `main` after PR #131, every agent on Anthropic (`claude-sonnet-4-6`), and
reached an applied formative evaluation. Times from the jobs store:

| Job | Time |
| --- | --- |
| Source discovery and preparation | 17 s |
| Curator syllabus | 3 min 09 s |
| Evaluator | 5 min 31 s |
| Teacher | 5 min 23 s |
| Trainer | 5 min 20 s |
| Runtime assessor draft | 15 s |

About 20 minutes of model time; no job failed or was rejected. The learner's synthetic answer to the M1 assessment
(accept or reject two AI-generated user stories) was of middling quality on purpose: it rejected the invented payment
story correctly and accepted the other story without noticing its real-looking e-mail address. The draft evaluation
gave levels 3 (flaw identification), 2 (claim attribution: no boundary case) and 0 (data-privacy check: the e-mail
address not flagged), and a result that asks the learner to revisit the personal-data issue. The Evaluator's rubric
had a privacy criterion because of the requirements above.

Findings in the studio: #132 (an existing course id as delivery course), #133 (pending activation and membership
proposals), #134 (the next action on long review pages). The script above already works around them. The first
`stack.sh` did not create the empty learning store, which the API and the worker refuse to create; fixed.

## Second run (30 November – 1 December 2026, check C2 at M3)

The owner ran the script again on `main` at 8146883 with the Learner API and the learner app started by hand beside
the S11 stack (#170, fixed by S13c in `stack.sh` and the script above), every agent on Anthropic
(`claude-sonnet-4-6`). Build, release, delivery, opening with a course code, join, attempt, assessor draft (levels
2/1/2, as expected), applied and read in "My progress": all worked, except guided practice. From the assessed
activity M1-F-A1 the coach and the Teacher never answered: jobs 7–9 failed on a plan rule (#161).

| Job | Time |
| --- | --- |
| Curator syllabus | 3 min 47 s |
| Evaluator | 14 min 57 s |
| Teacher (one unit) | 5 min 57 s |
| Trainer | 8 min 01 s |
| Runtime assessor draft | 20 s |

Findings, filed as issues:

| Issue | Finding | Status |
| --- | --- | --- |
| #161 | the coach and the Teacher never answer from an assessed activity (a plan rule) | S13c (D45) |
| #162 | a refused plan is shown as a transient failure, with no reason recorded | S13c |
| #163 | about 96k input tokens per Lead call on an 8-unit course | open |
| #164 | the Curator gave EXPLAIN to one unit and ASSESS to none despite the blueprint | open |
| #165 | the assembled review rejects applied inputs and contradicts the block review | open |
| #166 | an answer key in a learner-visible stimulus (M3-R-A1) | open |
| #167 | items that need live pair artefacts have no stimulus the learner app can show | open |
| #168 | the Teacher and the Evaluator use different story sets for the same case | open |
| #169 | the policy preview cannot be downloaded after applying the import, and hides the next step | open |
| #170 | `stack.sh` and this script predate the learner app | S13c |

## Third run (31 December 2026, check C2 closed)

The owner ran the script on `main` at 1a65026 (S13c merged) with `stack.sh` as above, every agent on Anthropic
(`claude-sonnet-4-6`), and drove the studio and the learner app through steps 1–21. Guided practice now works with
real agents: the coach and the Teacher answered from both assessed activities of M1 on which the teacher turned the
help on (M1-F-A1, M1-C-A1), the coach from a practice activity, and an assessed activity whose help is off showed no
ask button (D45). The assessor's draft gave levels 3/3/3 with reasons that quote the response; applied, it was read
in "My progress". The synthetic answer missed one of the four problems on purpose, but the rubric asks for two, so
this run did not test how the levels discriminate. The owner closed C2.

Two jobs failed for the provider account, not the prototype: an expired API key (Curator, job 3) and no credit left
(Trainer, job 7). Both were queued again after the fix.

| Job | Time | Input tokens | Output tokens |
| --- | --- | --- | --- |
| Source discovery and preparation | 20 s | — | — |
| Curator syllabus (8 units) | 3 min 21 s | 162k | 9.6k |
| Evaluator (8 assessments and rubrics) | 6 min 02 s | 221k | 19.5k |
| Teacher (4 EXPLAIN units) | 5 min 59 s | 659k | 16.9k |
| Trainer (7 practice activities) | 5 min 46 s | 661k | 17.5k |
| Learner questions (jobs 9–12) | 16–48 s each | 17.5k–19k each | 0.4k–1.6k each |
| Runtime assessor draft | 20 s | 3.1k | 0.7k |

About 1.78M input and 67k output tokens in all, about 6.3 USD at list price. The Lead makes 64% of the input
(11 calls, ≈224k input tokens each in the Teacher and Trainer jobs) and writes 6k tokens in all. D39's direct plan
skips the Lead's planning for a learner question, but the Lead still reviews every answer: about half of its tokens
and 30–40% of its time. The owner rates time and tokens too high on both sides: #191, high priority, and D46 for a
dedicated step.

Findings:

| Issue | Finding |
| --- | --- |
| #191 | token and latency budget for authoring jobs and learner questions (follow-up of #163), high priority |
| #192 | queueing a job again after a failure reuses the request id and does nothing (reload the page meanwhile) |
| #193 | a job failed by the model provider (credentials, credit) does not say why in the studio |
| #194 | the generator's self-correction in a learner-visible stimulus (M3-R-A1) |
| #195 | learner questions are not grounded: retrieval finds no documents, the Teacher answers `PARTIAL_RESULT` |
| #196 | an evaluated attempt does not stand out on "Attempts to evaluate" |
| #165 | confirmed: the assembled review rejects the Teacher for the applied assessments and accepts the Trainer with the same ones |
| #164 | again no ASSESS unit in the syllabus; the Teacher writes only for the 4 units planned EXPLAIN (none in M3) |

## Known limits

- A FORMAL evaluation verifies nothing without an authored verification rule; the state stays IN_PROGRESS/UNVERIFIED.
- A second attempt by the learner before an evaluation is applied makes that evaluation proposal stale (Chat 29,
  finding 3): apply it first.
- `live_worker.py` and `stack.sh` call a paid provider: run them only with the owner's authorization.
- The WP3 corpus has no Software Engineering sources: the SE content is not grounded.
