# Prototype roadmap — role applications over ALM

Prepared on 8 November 2026 at `main` `64b6a7e` (PR #72 merged). This is the
execution plan for the working prototype. It is not evidence that any step is
done. Architecture and module rules come from the
[role-applications plan](role-applications-plan.md); this file fixes the order,
the scope of each step and how each chat works. If the two disagree, this file
wins until the owner changes it.

## Direction

- **ALM is the reference model.** The prototype is built on the ALM service and
  its contracts. The AIM-PRO metamodel will be revised and SCN01 will be replaced
  by other scenarios. AIM-PRO mappings are later work and block no step. AIM-PRO
  and jjodel exports are never edited.
- **Goal:** a working prototype for each human role (reviewer, author, learner,
  then organisation), reached through small, verified steps.
- **One state authority.** `LearningService` and its store own every write.
  Applications never call agents, models, the database or MCP directly.
- **Every generated artefact is a proposal** that a human decides and applies.

## Owner vision (9 November 2026)

Stated by the owner after using the S07 review inbox (Chat 15 handoff, "Owner
validation"). It is the target of the steps below; this revision maps it onto
them and names what is new.

- **Teachers and trainers build a course progressively**: the syllabus, its
  lessons, activities, targets and competences first, refined step by step,
  then the rubrics, the assessments and the other parts of the course. Agents
  help improve the quality of the course; people decide.
- **An AIM-PRO model can be uploaded** to start the build of a course.
- **The studio shows the course in sections**: the syllabus, the assessments,
  the rubrics, the materials and the process behind them, not only a review of
  one proposal.
- **The course is validated** and then becomes usable by learners and trainers.
- **Learners** sign in, see the courses they are enrolled in, open one, see its
  material and syllabus, take part in learning activities, do exercises and
  assessments, and talk to the Socratic agent.

| Vision | Step | Status after this revision |
| --- | --- | --- |
| Course in sections | S07b | done (read only): PR #90, reaching `main` through PR #92 |
| Review in plain words | S07 | teacher view done for assessments (reaching `main` through PR #92); other proposal kinds in S09c |
| AIM-PRO upload starts a build | S09a | done: PR #98 (course created from the studio, upload, Curator job, project initialization) |
| Sources prepared, then accepted by the teacher | S09a2 | done: PR #103 (discovery and preparation jobs, the teacher's choice, job list) |
| Progressive refinement with agents | S09b | done: PR #105 (syllabus in words, Curator revisions and teacher edits, compared by learning target); the review of each Curator draft made visible, retried and calibrated in Chat 20 (PR #108) |
| Rubrics, assessments, teacher and trainer content | S09c (was S09) | needs S08 |
| Course validation | S10 | activation blocked by D4 until S11 |
| Learner: my courses, material, syllabus | S12, S13 (extended) | needs S11 and D19; D20 decided |
| Learner: activities, exercises, assessments, Socratic agent | S13 | needs S11 |
| Trainers using the validated course | open | D21 (owner direction recorded, still open) |

## Verified baseline (8 November 2026)

| Fact | Value | How verified |
| --- | --- | --- |
| `main` | `64b6a7e` | `git log --oneline -1` |
| Offline suite | 570 tests OK, 4 skipped | `unittest discover -q` with telemetry off |
| Generated contracts | OK | `python -m aimpro.generate --check` |
| CI jobs | `generated-contracts`, `authoring-architecture`, `offline-evaluation` | `.github/workflows/aimpro-contracts.yml`; CI uses Python 3.11, local `.venv` is 3.12.7 |
| Store | SQLite only, in `learning/store.py` | direct `store.db` use in 10 core modules: `learning/{service,generation,projects,releases,decisions}.py`, `aimpro/{source_service,syllabus_service,bindings,execution_setup,trace}.py`; 12 test modules also use it |
| Release/import | `learning/releases.py` (R1) | PR #72; guide `docs/architecture/releases.md` |
| Activation | refused while an ASSESS activity has no runtime role (D4) | `RELEASE_RUNTIME_ROLE` in `learning/releases.py` |
| Web stack | none yet: no `services/`, no `apps/`, no FastAPI dependency | `ls`, `requirements.txt` |
| Toolchain | Node 22.22.2, Docker 29.8.2; `psycopg[binary]==3.2.12` already pinned | local commands |
| Repository | `aim-pro-eu/AIM-PRO-AILiteracy` (renamed from `py-prototype`, transferred from `thesis-fedfalco-2026` on 2026-11-19) | `gh repo view` |

Facts in this table are a snapshot. Every chat re-verifies the ones it uses.

## Decisions

Every decision (the owner's decisions in force, the proposed defaults approved with this roadmap,
the open ones) lives in [decisions.json](decisions.json), is changed only through `./aim` and is
rendered in [DECISIONS.md](DECISIONS.md). Agents propose (`./aim propose`); only the owner accepts or
rejects.

<!-- aim:decisions start: generated by ./aim, do not edit -->
Decisions waiting for the owner and open decisions. The full log, with every accepted decision, is
[DECISIONS.md](DECISIONS.md).

| Id | Status | Question or proposal | Blocks |
| --- | --- | --- | --- |
| D6 | open | Sending the convergence draft to `rik99` | nothing in this roadmap |
| D16 | open | Scenario input independent of the AIM-PRO export (today the Curator reads the AIM-PRO project export) | nothing before S13; needed when scenarios change |
| D17 | open | Deployment owner and shared environment | any shared deployment |
| D21 | open | The trainer's role once a course is validated, beyond authoring trainer content. Owner direction (9 Nov 2026), to be clarified: the trainer is used to give learners practice, a kind of Socratic agent that hands out exercises with a method. Open points: whether the trainer is a person, an agent or both, and how it relates to the Socratic coach of S13 | after S13 |
| D28 | open | A Curator revision of the syllabus in use. Today an applied syllabus can be edited by the teacher but not revised by the Curator: a revision needs a revision request, and a decision on an applied proposal is not one. Options: a revision job that carries its own reason, or a new decision kind (Chat 19 finding 2) | when a course is refined after it is applied |
| D29 | open | The form of the optional agent review of a teacher's edit (D27): a job that records a new proposal with the review agent's verdict, or a review record beside the edited proposal. Needs a model call (Chat 19 finding 3) | before the review of an edit is offered |
| D31 | open | Whether a citation that is true but only loosely relevant to its unit may stand when the draft declares the transfer to the audience as a gap. Since D30 the review agent accepts it and the teacher judges its relevance from the gaps and the excerpts in the syllabus view; the alternative is a further calibration that asks for relevance to the unit's purpose (Chat 20 finding 5) | before the syllabus review is relied on without a teacher reading the gaps |
| D32 | open | Details of the review loop (D30): whether the drafts the review agent refused are kept beside their verdicts (up to three syllabi per request), and whether an administrator's abandonment stops the loop between drafts instead of at the final write (Chat 20 findings 2 and 3) | none; when the review of a draft is audited, or long jobs are abandoned |
| D33 | open | A measurement of the syllabus review with another `lead` model than the free `nvidia/nemotron-3.5-super-vl:free`, with the owner's authorization for the live runs; the configured models are not changed without the owner (Chat 20 finding 6) | none; before a shared deployment chooses its models |
| AN3 | open | Learner data, governance, twins, dashboards | Phase 7 of the role plan; not scheduled here |
| AN6 | open | Organisation documents and guidance | S15 |
| D44 | proposed | Option B2: an evaluation draft depends only on its own learner and on the course itself. It goes stale on the evaluated learner's new attempt at the same activity, on another evaluation applied to that learner for the same activity, or on a change of the course (model, policy, staff membership, release). Another learner's join, attempt or applied evaluation, with the learning states that evaluation records, leaves the draft applicable, and the application keeps them. Proposals other than evaluation drafts keep the current rule. | — |
<!-- aim:decisions end -->

## Working protocol for every chat

Each step is one chat and normally one PR. A step may need a second chat; it
then continues the same step id. The `./aim` harness does the bookkeeping of
this protocol (see the [harness guide](harness-guide.md)); the rules are the
same.

1. **Start by verifying.** Read `AGENTS.md`, this file, the previous handoff and
   the files the step names (`./aim prompt SNN` lists them). Run `./aim status`,
   `./aim log`, `git status`, `gh pr list --state open` and the baseline
   (`./aim check baseline`). Report any difference from what the previous
   handoff says before changing anything.
2. **Claim the step and open its issue.** `./aim claim SNN --agent <name>
   --worktree` marks the step in progress, gives the chat its number and
   creates the worktree and branch. Create a GitHub issue titled with the step
   id, with the step's acceptance list as a checklist. Work against that issue.
3. **Stay in scope.** Do only what the step lists. Anything else found goes into
   the handoff under "Findings", not into the PR.
4. **Never decide for the owner.** If an open decision blocks the step, record
   it with `./aim propose` (or `./aim block SNN --reason …`), stop and ask. Do
   not pick an option and continue. Only the owner runs `./aim accept` and
   `./aim reject`.
5. **Contracts before code.** Write or extend the contract test first (schema,
   OpenAPI snapshot, store interface, parity test), then the implementation.
6. **Evidence for every claim.** The handoff quotes commands and their results,
   commits and CI run links. Anything not verified is written as "not verified".
   Never infer an earlier state from memory or from a previous chat.
7. **Verification before publishing.** Run the step's commands plus the full
   baseline (`./aim check baseline`: the offline suite, `python -m
   aimpro.generate --check`, the OpenAPI and evaluation checks, the front-end
   checks). Publish a focused PR, wait for CI and report its result.
8. **Handoff.** `./aim handoff SNN --agent <name> --done … --next …` writes
   `docs/plans/handoffs/chat-NN.md` from the template (step id, objective,
   baseline, changes, verification, findings, open decisions, the exact next
   step); replace every `TODO(aim)` with evidence. An agent that stops early runs
   the same command: it appends an update for the next agent. Then
   `./aim review SNN --pr <number>`. Include `docs/plans` in the PR.
9. **Plan changes.** A chat never edits this roadmap, `steps.json` or
   `decisions.json` on its own initiative, except through the commands above.
   It proposes a change in the handoff; the owner applies it in a PR.

Stop and report instead of continuing when: a test that passed at the start now
fails for reasons outside the step; the step needs a model call, a live run or
real data; an AIM-PRO/jjodel export would change; or the step's acceptance
cannot be met within its scope.

Standing limits for all steps: no model calls without explicit owner
authorization; tests use synthetic data and block outbound network except the
explicitly configured local test services (PostgreSQL, Keycloak) of the step;
no learner personal data; no change to AIM-PRO/jjodel exports or to the ALM
metamodel.

## Steps
<!-- aim:steps start: generated by ./aim, do not edit -->
| Step | Role-plan phase | Result | Depends on | Status |
| --- | --- | --- | --- | --- |
| S01 | 0a | Store transaction API; no SQL outside `learning/store.py` | this roadmap | done: PR #75 |
| S02 | 0b | PostgreSQL store backend, copy tool, CI service | S01, D13 | done: PR #77 |
| S03 | 0c | API skeleton, OpenAPI check, OIDC with Keycloak | S02, D8, D9, D11 | done: PR #79 |
| S04 | 0c | Front-end workspace and studio shell with login | S03, D12 | done: PR #81 |
| S05 | 1 | Read-only Authoring API, policy resolver, synthetic seed | S04, D10, D15 | done: PR #83 |
| S06 | 2 | Review endpoints: decide and apply with review key | S05 | done: PRs #85, #87 |
| S07 | 2 | Studio review inbox, with a teacher view — **milestone M1: first usable app** | S06 | done: PRs #88, #92 |
| S07b | 2 | Studio course overview, read only (owner, 9 Nov 2026) | S07 | done: PRs #90, #92 |
| S08 | 3 | Agent job worker and progress stream | S07b, D14 | done: PR #95 |
| S09a | 4 | Course from an uploaded AIM-PRO model: course creation, upload, Curator job, syllabus proposal, project initialization | S08, D23, D24 | done: PRs #98, #100 |
| S09a2 | 4 | Source preparation as a job; the teacher reviews and accepts the prepared sources for the Curator | S09a, D22, D26 | done: PR #103 |
| S09b | 4 | Progressive refinement of the syllabus with the Curator and the teacher | S09a, D18, D27, D30 | done: PRs #105, #108 |
| S09c | 4 | Rubrics, assessments, teacher and trainer content from the studio; teacher view for every proposal kind | S09a, S09a2 for prepared sources | done: PRs #111, #113, #116, #122 |
| S09d | 4 | Generation by blocks of units: a 48-unit course gets its assessments and content with the configured model (owner, 11 Nov 2026; before S09c2 part 2) | S09c, D34 | done: PR #119 |
| S10 | 8 | Course validation: release and delivery views — **milestone M2: authoring to delivery** | S09c, D35 | done: PRs #124, #126, #128 |
| S10c | — | Studio: the apply message of an import does not depend on timing (#177) | — | done: PR #181 |
| S11 | — | Runtime assessor role and evaluation adapter (G7); course membership (D25) | S10, D25, G7 | done: PRs #130, #131 |
| S11b | — | Studio flow fixes from the SE-AI case study: an existing course id as delivery course (#132), pending activation and membership proposals (#133); batch membership (D36) | S11, D36 | done: PR #139 |
| S12 | 5 | Learner API, including the learner's own courses (#136) | S11, D19, D20 | done: PRs #137, #142, #143 |
| S12b | — | Teams-style enrolment: a course code or link for students, students added by the teacher in the same way, a course version that enrolments leave unchanged, automatic subject keys (D9 revised) (#141) | S12, D37, D9 | done: PRs #146, #147 |
| S13 | 5 | Learner app: my courses, course view, practice — **milestone M3: learner practice end to end**; the stale rule for evaluation drafts is decided here with the owner | S12, S12b, D38 | done: PRs #148, #149, #156 |
| S13b | — | Review and release readability for the teacher: release views (#125), the next action on long review pages (#134) | S13, C3, the layout owner | todo |
| S13c | — | Guided practice with real agents: the coach and the Teacher answer from the activities the teacher allows (#161), a refused plan says why (#162), the SE-AI stack for M3 (#170) | S13, D45 | done: PR #189 |
| S13d | — | Token and latency budget: the Lead reviews from ids, intents and summaries, designers get per-unit context, learner questions run on a minimal context (#191, #163) | C2, D46, before S19 and S20 add more agents (D46) | todo |
| S14 | — | Scenario input independent of the AIM-PRO export | D16, D40 | skipped |
| S15 | 6 | Organisation context and guidance | AN6, decision 6 details | todo |
| S16 | — | Teacher-authored course structure: a course created without an AIM-PRO export, its phases and lessons written or imported by the teacher, reviewed and applied | D40 | todo |
| S17 | — | The teacher's lesson material: upload, text extraction, review, the agent-use flag per material, and use by the agents as sources | S16, D41 | todo |
| S17b | — | The Curator's suggested materials for a teacher-led course, per lesson, each accepted or refused by the teacher and flagged as in S17 | S17, D40 | todo |
| S18 | — | Lesson content by the teacher: explanations, exercises and assessments written by hand per lesson, with the checks of the generated content | S16, S17 | todo |
| S19 | — | AI support of the course: the catalogue of support agents switched on by the teacher, and agent proposals that decorate a lesson inside it | S18, D42 | todo |
| S19b | — | New support agents: Synthesizer (lesson summary) and Mind map (concept map of a lesson), with their output kinds, checks and learner view | S19, D42 | todo |
| S20 | — | The runtime honours the agents the teacher switched on; the learner sees what the AI can help with | S19, S19b | todo |
| S21 | — | Delivery flow v1, as D43 decides: what is available next and what is needed to pass | D43 | todo |
| S22 | — | Only if D43 chooses it: offline export of released synthetic courses to LPMN, profile checks and simulation | C5, D43 | todo |
<!-- aim:steps end -->

Planned order (owner, 17 November 2026, after the SE-AI case study): Chat 30 writes
the D19 and D36 options for the owner and specifies S12 (done, PR #137); then S11b
(done, PR #139); then S12 (part 1, part 2; done, PRs #142 and #143), S12b (Teams-style enrolment, D37;
owner, 18 November 2026; done, PRs #146 and #147) and S13; then S13b. The SE-AI case study (`examples/se-ai/`) is run again, with the
owner's authorization, as a live check at M3.

S14 and S15 are listed so they are not forgotten; they are specified when their
decisions exist. Phase 7 of the role plan (competence discovery, monitoring)
stays blocked.

Next (owner, 23 December 2026): **M4, the teacher-led course** (S16–S20), and
in parallel the investigation of the delivery flow (D43, M5). See
[Plan of 23 December 2026](#plan-of-23-december-2026-teacher-led-course-m4-and-delivery-flow-m5).
S13b and C2 stay as they are and can run alongside.

### S01 — Store transaction API

**Goal.** Every core use of the database goes through `LearningStore` methods,
so a second backend can be added without touching business code.

**Scope.**

- Add to `LearningStore`: a write-transaction context manager (today
  `with store.db: store.db.execute('BEGIN IMMEDIATE')`), a read-transaction
  context manager (today `BEGIN`), an `in_transaction` property, request
  reservation (today `INSERT INTO requests …` in `projects.py`, `releases.py`),
  and a query for recorded request results (today `releases._recorded`).
- Replace the direct `store.db` uses in the 10 core modules listed in the
  baseline. Keep their transaction boundaries exactly.
- Add an architecture test that fails when `learning/` or `aimpro/` (except
  `learning/store.py`) contains `.db.`, `execute(` on a store connection, or SQL
  keywords in string literals.

**Not in scope.** PostgreSQL; schema changes; changing tests that inspect SQLite
directly, unless they break (they may keep `store.db`).

**Acceptance.**

- [ ] No direct database access outside `learning/store.py` in `learning/` and `aimpro/`, enforced by a test.
- [ ] Transaction boundaries unchanged: the existing concurrency and replay tests (`test_authoring_projects`, `test_releases`, `test_learning_store`) pass unchanged.
- [ ] Full offline suite and `aimpro.generate --check` pass; CI green.

### S02 — PostgreSQL store backend

**Goal.** The ALM store runs on PostgreSQL with the same guarantees as SQLite.

**Scope.**

- A backend selected by URL: a file path or `sqlite:///…` keeps SQLite;
  `postgresql://…` uses psycopg 3. Same logical tables (entities, contexts,
  operations, requests) and schema version, following D13.
- Same guarantees: serialized writes, consistent read snapshots, immutable
  versions, exact request replay, latest-by-insertion in `owned`.
- A test helper that runs a chosen set of suites on both backends:
  `test_learning_store`, `test_learning_service`, `test_learning_decisions`,
  `test_authoring_projects`, `test_releases`, `test_authoring_cycle`. PostgreSQL
  runs only when `ALM_TEST_POSTGRES_URL` is set; the network blocker allows only
  that host.
- `python -m learning.copy_store --from <sqlite path> --to <postgresql url>`:
  one-way copy, refuses a non-empty target, verifies row counts and payload
  hashes.
- CI: a job with a `postgres:17` service container running those suites.
- `compose.alm.yml` with a local PostgreSQL for development.

**Not in scope.** Moving existing local databases; the jobs schema (S08).

**Acceptance.**

- [ ] The listed suites pass on both backends, locally and in CI.
- [ ] Concurrent identical requests on PostgreSQL produce one recorded result (port of the existing SQLite concurrency test).
- [ ] Canonical payload bytes are identical after a round trip on both backends.
- [ ] The copy tool reproduces a synthetic database; counts and hashes match.
- [ ] SQLite behaviour is unchanged; full offline suite green.

### S03 — API skeleton and identity

**Goal.** A FastAPI service skeleton that authenticates users through Keycloak
and maps them to policy subjects, with no business endpoint yet.

**Scope.**

- `docs/architecture/role-applications.md`: process boundaries, job contract,
  module rules, identity flow (from the role plan, updated with D8–D10).
- `services/api_common/`: app factory, module registry, error mapping
  (`StateConflict` → 409, authorization failure → 403, validation → 422,
  anything else → 500 without detail), request-id propagation, health endpoint.
- Authorization errors need a distinct type: add `AuthorizationError(ValueError)`
  in `learning/policies.py`, raised by `authorize`; existing callers keep working.
- OIDC per D8/D9: login, callback, logout, session store, CSRF check,
  `identity-map.json` loader. Unit tests use a locally generated key pair and an
  in-memory JWKS, with no network.
- `compose.identity.yml` with a pinned Keycloak image and a checked-in dev realm
  export (synthetic users only); a documented manual smoke test.
- OpenAPI snapshot in `services/openapi/authoring.json` and
  `python -m services.api_common.openapi --check`, run in CI.

**Acceptance.**

- [ ] `--check` fails on drift and passes on the snapshot; runs in CI.
- [ ] Unit tests cover login callback, session, CSRF refusal, unmapped user 403, expired or foreign-issuer token refusal.
- [ ] Error mapping covered for each class above.
- [ ] Manual Keycloak smoke test recorded in the handoff (commands and result).
- [ ] No core behaviour change; full offline suite green.

### S04 — Front-end workspace and studio shell

**Goal.** A buildable front-end workspace with a studio that logs in and shows
the signed-in subject.

**Scope.** `apps/` with npm workspaces (D12): `packages/api-client` generated from
the OpenAPI snapshot, `packages/ui` (tokens and base components meeting WCAG 2.1
AA), `packages/auth` (session calls to the BFF), `studio/` shell with login,
logout and an English string catalogue. CI job: install, type-check, unit tests,
build, and a check that the generated client matches the snapshot.

**Acceptance.**

- [ ] `npm run build` and `npm test` pass in CI.
- [ ] The client check fails when the snapshot changes without regeneration.
- [ ] No user-visible string is hard-coded in components (lint rule or test).
- [ ] Manual login through local Keycloak reaches the shell (recorded in handoff).

### S05 — Read-only Authoring API

**Goal.** Staff can read contexts, proposals and projects through the API.

**Scope.**

- Policy resolver (D10).
- Synthetic seed command (D15), building contexts, a project, pending and applied
  proposals and a release through the production commands.
- Endpoints: context summary (`show`), pending proposals with exact payload and
  review payload key, project inspection, approved project syllabus, release
  inspection (`show-release`). Response models built from existing records; no
  raw store rows.
- Parity tests: for each endpoint, the same references as the CLI on the same
  seeded database.

**Acceptance.**

- [ ] Each endpoint has a parity test with the CLI.
- [ ] A learner-only subject gets the same redaction as `show` today.
- [ ] A context whose policy file is not installed is reported as unavailable.
- [ ] Endpoints never write (database change counter unchanged).
- [ ] OpenAPI snapshot updated; client regenerated.

### S06 — Review endpoints

**Goal.** Decide and apply through the API with the same guarantees as the CLI.

**Scope.** `decide` requires the reviewed payload key the client saw; a mismatch
returns 409. `apply` requires an operation id; replay returns the same change.
Add a service method that takes the expected key, if needed, with tests first.

**Acceptance.**

- [ ] A stale key is refused with 409 and records nothing.
- [ ] CLI and API decisions are interchangeable on the same database (tests both ways).
- [ ] Reviewer-role checks are unchanged (administrative, content, assessment authority).
- [ ] CSRF required on both endpoints.

### S07 — Studio review inbox (M1)

**Goal.** A reviewer completes a review in the browser.

**Scope.** Pending queue; payload viewer with diagnostics; diff against the
previously applied version of the same artefact; separate approve and apply
steps; conflict handling (reload on 409). Playwright tests on the seeded
database.

**Acceptance.**

- [ ] Browser test: review and apply an Evaluator proposal on the seed database.
- [ ] Browser test: a payload changed after loading is refused and reloaded.
- [ ] Accessibility check (axe) passes on the inbox views.
- [ ] Handoff includes a short owner test script for teacher validation.

### S07b — Studio course overview

**Goal.** A teacher or trainer sees the whole course of a context in sections.

**Scope.** Done in PR #90 (issue #89): a read-only course page from the context
summary (structure, outcomes and competences, strategies, assessments,
materials, history), linked with the review inbox. No API change.

### S08 — Agent job worker

**Goal.** Generation runs in a worker, outside HTTP requests, with progress.

**Scope.** `services/jobs`: job store (D14), job-kind registry with one entry per
existing generator and Curator command, worker loop, in-memory event sink fed by
`agent_system/events.py`, server-sent-events endpoint, abandon mapping. Model
credentials load only in the worker. Tests use the synthetic generator models.

**Acceptance.**

- [ ] A queued Evaluator job ends as a pending proposal visible in the inbox.
- [ ] A replayed `request_id` returns the same job and constructs no model.
- [ ] An interrupted job can be abandoned by an administrator.
- [ ] The event stream carries no content (strict event log in tests).
- [ ] The API process imports no model client (test).

### S09a — Course from an uploaded AIM-PRO model

**Goal.** A teacher starts the build of a course by uploading an AIM-PRO model.

**Scope.** Upload of an AIM-PRO project export in the studio (size and format
checks; the file is stored as received and never edited), the Curator job that
reads it (S08), its diagnostics shown in plain words, and the resulting
syllabus proposal reviewed in the inbox and visible in the course overview.
Project initialization from the approved syllabus.

**Done** in PR #98 (issue #97, handoff `docs/plans/handoffs/chat-17.md`), with
D22–D24 taken when the step started. Course creation from the studio (D23) was
added to the scope by the owner.

**Acceptance.**

- [x] Browser test: upload the synthetic AIM-PRO export, run the Curator job with the synthetic model, review and apply the syllabus, initialize the project.
- [x] An invalid file is refused with its reason; nothing is recorded.
- [x] The uploaded bytes are kept unchanged (digest test).
- [x] A course created from the studio gets its own new policy file and a PREPARATION/DRAFT context; only listed creators may create one; existing policy files are never changed.

### S09a2 — Source preparation as a job

**Goal.** A teacher has the sources of a course prepared, reviews them and
decides whether the Curator uses them (D22).

**Scope.** The job kind `prepare-aimpro-syllabus-sources` (today CLI only)
queued from the build page, with its source plan (queries, documents, coverage
requirements) entered in the studio; a job outcome for "completed, awaiting the
teacher's choice" in the job contract and the guide; a view of the prepared
sources in plain words (documents, excerpts, licence verdicts as usage
conditions); the teacher's acceptance, after which the Curator job runs on the
accepted preparation (`prepared_sources`) instead of a single query. Moved here
from S09c: source preparation with licence verdicts.

**Done** in PR #103 (issue #101, handoff `docs/plans/handoffs/chat-18.md`), with
D26 taken when the step started.

**Acceptance** (confirmed by the owner):

- [x] Browser test: prepare sources with the synthetic retrieval, review them, accept them, run the Curator on them, review and apply the syllabus.
- [x] Sources not accepted are never used by a Curator job (test).
- [x] A replayed request id returns the same preparation and runs no retrieval again.

### S09b — Progressive refinement with the agents

**Goal.** A teacher refines the syllabus and the design step by step with the
agents: lessons, activities, targets, competences.

**Scope.** Defined with the owner from D18: a conversation with the Design
Agent and manual edits of the proposed content, both producing proposals. At
least: a revision request whose reason the next generation receives, a
teacher's edit of a proposal recorded as a new proposal by that person, the
regenerated or edited proposal compared with the previous one in the teacher
view, and the course overview after each applied step.

**Done** in PR #105 (issue #104, handoff `docs/plans/handoffs/chat-19.md`), with
D27 taken when the step started: the Curator holds the conversation for the
syllabus. Refinement of the design beyond the syllabus (activities and content)
comes with the proposal kinds of S09c; D28 and D29 stay open.

**Follow-up (Chat 20).** Real Curator drafts were mostly refused by the review
agent and the teacher could not see why. PR #108 (issue #107, handoff
`docs/plans/handoffs/chat-20.md`) took D30: the review of every draft is kept
and shown, a refused draft is retried within the job, the review of a revision
receives what the teacher asked, and three review clauses were calibrated on
live verdicts (before: 3 of 4 jobs proposed, 2 over-strict refusals; after: 4
of 4 at the first review). D31–D33 stay open.

**Acceptance** (confirmed by the owner):

- [x] Every syllabus proposal has a teacher view in words: units with title, purpose and intents; competencies and practices by their text, not their ids; the cited excerpts with their purpose and limitations (unit test, and a browser test on the synthetic seed).
- [x] A syllabus proposal is compared with the course's current syllabus: units paired by learning target, shown as added, removed, changed or unchanged, with the changed fields (unit tests, including several units on one target and a course without a syllabus).
- [x] A revision request carries its reason to the next Curator generation, and the new proposal is compared with the previous proposal (test with the synthetic models: the reason reaches the prompt).
- [x] A teacher's manual edit of a syllabus proposal is recorded as a new proposal by that teacher and compared with the one it edits.
- [x] After each applied step, the course overview shows the applied syllabus.

### S09c — Rubrics, assessments and content from the studio

**Goal.** An author runs the rest of the authoring cycle from the studio.

**Scope.** The former S09: job forms for Evaluator, Teacher and Trainer showing
the exact inputs; binding proposals (source preparation moved to S09a2). A teacher view for every proposal kind
(teacher and trainer content, completion rules, release, import), as S07 did
for assessments.

**Acceptance.**

- [ ] Browser test: the synthetic authoring cycle reaches the same project state as `tests/test_authoring_cycle.py`.
- [ ] Each form shows the exact refs it sends; a stale base is refused and reloaded.
- [ ] Every proposal kind of the seed has a teacher view (browser test).

### S09d — Generation by blocks of units

**Goal.** A 48-unit course gets its assessments, teacher and trainer content
with the configured model. In the owner's trial of 11 November 2026 one
Evaluator response for 48 units reached the wall-clock deadline of a model call
(Chat 22 handoff). Decisions: D34.

**Acceptance** (issue #118).

- [ ] The Evaluator, Teacher (unstructured) and Trainer write a request in blocks of 12 target units; each block is reviewed on its own (D30, up to three drafts), the assembled draft once; one proposal per job.
- [ ] Accepted blocks are reused by a new job over the same exact inputs without a model call.
- [ ] Every attempt names its block (or the final review) and is shown in the studio; the job list shows the block progress.
- [ ] A block whose response does not fit, or whose drafts all fail the checks, is written in two halves down to one unit; a block not accepted by the review agent, and a final review not `ACCEPT`, are proposed with a fixed notice; the structured Teacher and the Curator are unchanged.
- [ ] One owner-authorized live Evaluator job on `antonio-lpo`, recorded in the handoff.

### S10 — Course validation: release and delivery views (M2)

**Goal.** Release, import and activation from the studio: the owner's "course
validation". Activation stays refused while D4 holds (S11).

**Scope.** Views over `propose-release`, `show-release`, `propose-delivery-import`
(binding selection, policy preview download) and `propose-activation` (findings
shown, including the D4 refusal). Installing a policy preview stays a host
operator action, documented, not a browser action.

**Acceptance.**

- [ ] Browser test: release and import of the seeded project; activation shows `RELEASE_RUNTIME_ROLE`.
- [ ] The policy preview is shown in full and never replaces an installed policy.

### S10c — Studio: the apply message of an import does not depend on timing (#177)

**Goal.** After applying an import, the teacher always reads the import's message: the course stays unavailable
until an operator installs the reviewed policy preview.

**Scope.** #177, found by the `browser` job of #175 (`apps/e2e/delivery.spec.ts:66`, intermittent). In
`apps/studio/src/features/review/ProposalPage.tsx` the apply step is shown as soon as the proposal is `APPROVED`
and passes `view?.kind ?? 'other'`; `view` is `null` while the candidates reload after the decision, so an apply
pressed in that moment shows the generic "Change applied" message. Studio only; no API, store or contract change.
The page's structure stays as it is (S13b and the layout owner).

**Acceptance.**

- [ ] A studio unit test reproduces the race (the decision is recorded, "Apply the change" is pressed while the
  candidates are still loading) and fails before the fix: the import's message is expected.
- [ ] The apply step never applies with a kind it does not know yet: it waits for the proposal's view (for example
  it is disabled, with its reason in words, until the view is ready), or the kind comes from data that is already
  there; the generic message stays for the other proposal kinds.
- [ ] `apps/e2e/delivery.spec.ts` passes repeatedly (`npx playwright test e2e/delivery.spec.ts --repeat-each 10`
  or the repository's equivalent), and the browser suite passes.
- [ ] `./aim check baseline:apps` passes; synthetic data only, no model call.

### S11 — Runtime assessor role (G7)

**Goal.** ASSESS activities get a reviewed runtime role, so that activation can
be considered.

**Scope.** Specified in its own chat from G7 in
`docs/plans/handoffs/chat-07.md` and the evaluation flow in
`docs/architecture/authoring-lifecycle.md`. It needs an explicit owner decision
on how D4 is lifted before implementation.

**Done** in PR #131 (issue #129, handoffs `docs/plans/handoffs/chat-28.md` and
`chat-29.md`), merged as `287cfff`. The owner ran the whole flow live on
17 November 2026 (SE-AI case study, `examples/se-ai/README.md`).

### S11b — Studio flow fixes from the SE-AI case study

**Goal.** The delivery flow does not lead a teacher into refused or stale
proposals, and a class is enrolled in one propose–decide–apply cycle.

**Scope.** #132 and #133, and batch membership (D36): labels and data for #132
and the pending warnings; core, CLI, API and studio for batch membership.
The core does not refuse a membership proposal while another is pending (D36).
Issue #138; acceptance proposed in `docs/plans/handoffs/chat-30.md`, started by
the owner on 17 November 2026.

**Acceptance.**

- [ ] Creating a delivery course with an existing id is refused in the form, in words; nothing navigates (#132).
- [ ] The course page shows a pending activation proposal with its link instead of "Propose activation" (#133).
- [ ] The members page lists the pending membership proposals with their links and says that one membership is applied at a time; once one is applied the others go stale and are proposed again (#133, D36).
- [ ] One membership proposal adds one or more members (a mapped subject with one of `CONTENT_RESPONSIBLE`, `ASSESSOR`, `LEARNER`, `OBSERVER`; never `ADMINISTRATOR`; no subject twice; none already a member) in one new policy version, through the core, the CLI, the API and the members page; replay and conflicting request ids behave as for one member; application rechecks the installed policy as today.
- [ ] Studio tests for each state; the S10 and S11 browser tests cover them (the S11 test proposes a second member while one is pending, and adds two members in one proposal).

**Done** in PR #139 (issue #138, handoff `docs/plans/handoffs/chat-31.md`), merged as `5f8db44`.

### S12 — Learner API

**Goal.** A separate learner process with LEARNING redaction.

**Scope.** Learner request as a job, attempt submission, own progress
(occurrences and approved states only); the learner's own courses (D19, for
now) and the learner's view of the validated course (D20 and its projection),
which changes LEARNING redaction. No authoring code importable. Specified on
#136 (Chat 30); probably two chats: part 1 the process, my courses, course view,
own progress and isolation; part 2 submission, the learner request as a job and
the finding 3 test.

**Acceptance** (confirmed by the owner on #136, 17 November 2026).

- [x] **Separate process.** `services/learner_api`, its own FastAPI app, OpenAPI file and `--check`, sharing `services/api_common`; an architecture test shows that no authoring module is importable from it.
- [x] **My courses (D19).** The LEARNING contexts with status ACTIVE where the signed-in subject holds `LEARNER` in the installed policy and in its participant record; a member whose membership proposal is still pending is not listed; the source of the list is one function (D37 may change it).
- [x] **Course view (D20).** From the validated course of the delivery, never from drafts or proposals: the syllabus structure, outcomes and competences, teaching strategies, materials, and for each assessment its activity, conditions, accepted evidence and rubric criteria and levels. No answer key (a test), no proposal, decision or other participant.
- [x] **Own progress.** The learner's own occurrences and evidence, own applied evaluations (each criterion's level and reason, the result) and own approved learning states; never a pending evaluation draft.
- [x] **Attempt submission** (`submit`), idempotent by request id; a learner still cannot propose, decide or apply, and a learner request still cannot persist an `Evaluation`: evaluations stay proposed and approved separately.
- [x] **Learner request as a job** (teacher and Socratic intents, Socratic option b), run by the job worker; tests use synthetic model responses only.
- [x] **Isolation.** Tests across two learners of one delivery, on every Learner API endpoint and on the Authoring API context summary: each learner reaches only their own data (closes the `show` gap of Chat 30). Every read leaves the table digests unchanged.
- [x] **Finding 3** recorded in a test: a learner's submit makes a pending evaluation draft stale (today's rule; decided in S13).
- [x] The seed (D15) gives a delivery with two synthetic learners. `python -m evaluation --check`, the full offline suite and `python -m aimpro.generate --check` pass.

**Done** in two parts: part 1 in PR #142 (handoff `docs/plans/handoffs/chat-32.md`),
merged as `66680de`; part 2 in PR #143 (handoff `docs/plans/handoffs/chat-33.md`),
merged as `f0e7510`. Issue #136 closed. Part 2 also makes `LearningService.request`
write only the run's own records, and records a learner's attempts and questions
under the learner's own request id (`learner:{subject}:{id}`, Chat 32 finding 1).

### S12b — Teams-style enrolment (D37)

**Goal.** A student joins a published course alone, with its code, or is added
by the teacher, and takes part at once; the course version stays the same
whatever students enrol, so the teacher's review queue is not disturbed.

**Scope** (issue #141; owner decisions of 18 November 2026: D37, D9 revised).
A delivery course opened to enrolment with a code in its reviewed policy (only
a digest of the code stored); a signed-in subject who gives the right code to
an ACTIVE delivery becomes a `LEARNER` participant, idempotent by request id; a
student added by the teacher is recorded the same way, as a participant only,
with no new policy version (this replaces D25/D36 membership for `LEARNER`);
proposals, approvals and the stale check use a course version that leaves out
participants and learners' own records, so enrolments never make a pending
proposal stale (S13 still decides whether a learner's new attempt makes that
learner's own pending evaluation draft stale; the ALM metamodel is unchanged,
so the technical record version still changes);
teaching staff are left as they are for now; automatic subject keys for
people of the configured issuer outside the identity map; "join with a code"
in the Learner API; the course code with "reset" and "disable" on the studio's
members page. Not in S12b: removing a member, promoting a member, a catalogue
of open courses (later, not yet planned); the learner app screens (S13).

**Specification** (owner answers of 18 November 2026, Chat 34, recorded on
#141). Opening a delivery to learners is one reviewed policy change, made once:
a new policy version with the delivery's *learner grant* (the learners' actions
and the delivery's scopes), proposed, decided and applied as D25. The code is
not in the policy: an administrator creates, resets and disables it at once;
it is derived from a host secret (`ALM_ENROLMENT_SECRET`) and a nonce of the
course, the store keeps the nonce and the code's digest, and administrators
see the code whenever they open the members page. The code alone finds the
course (a link `/join?code=…`); a wrong, reset or disabled code gets one answer
and records nothing. Course version: a proposal stays applicable when every
change since its base is a learner's event (a join or an attempt, never an
applied proposal) and the context record is unchanged outside `participants`,
`activityOccurrences` and `learningStates`; for an evaluation draft only joins
and `participants` count, so a learner's attempt still makes it stale (finding
3, decided in S13). Automatic
subject keys: `auto-` and 20 hex digits of SHA-256 over (issuer, `sub`), with
no write; the identity map may not use the prefix; valid in both APIs. Students
added by the teacher join at once, without a proposal, under the learner grant.
Two parts: part 1 the core and the APIs; part 2 the studio members page,
students added by the teacher, the seed and the browser test.

**Part 2 specification** (owner answers of 18 November 2026, Chat 35, recorded
on #141). Students added by the teacher are chosen among the people of the
identity map who are not members, or typed as keys (of the map or `auto-`); a
person reads their own key in the studio. The join link is
`<learner app>/join?code=…`, the learner app's address set when the studio is
built (otherwise the studio's origin), shown as text: no page serves it before
S13, and the page says so. The browser test runs the Learner API in the test
stack (port 58002, its own client in the dev realm): a person outside the map
signs in there and joins with the code. The studio's "unmapped" page goes; a
person with no course sees their key on the home page. The Authoring API no
longer offers or accepts `LEARNER` in a membership proposal (the core still
applies one recorded before).

**Acceptance** (confirmed on #141, 18 November 2026).

Part 1:

- [x] **Learner grant.** A participant with only `LEARNER` in a delivery whose installed policy has the grant reads, interacts and submits there exactly as a learner named in the policy (D25 learners keep working) and reads the grant's scopes; learners never gain `propose`, `decide` or `apply`.
- [x] **Opening is reviewed.** A new policy file (never changing an installed one) and a proposal that changes only the policy reference; nothing is open until a person applies it; application rechecks that exactly that policy is installed.
- [x] **The code.** Created, read, reset and disabled by an administrator of an open delivery; only the nonce and the digest stored; a reset or disabled code is refused; learners and other staff cannot read or change it.
- [x] **Joining with the code.** A `LEARNER` participant of that ACTIVE delivery at once, idempotent by the learner's request id; joining again returns the same course; a wrong, reset or disabled code, or a course not ACTIVE, records nothing and answers the same way; the course is in "my courses".
- [x] **Course version.** Joining leaves every pending proposal applicable, a pending evaluation draft included; applying a proposal never drops a participant or a learner's record recorded after it was made; a learner's attempt still makes a pending evaluation draft stale; a proposal recorded before S12b still applies when nothing changed since.
- [x] **Automatic keys.** Stable `auto-` keys for people of the configured issuer outside the identity map; a map entry using the prefix is refused; a mapped person keeps their key.
- [x] **APIs.** Learner API "join with a code"; Authoring API: propose opening, read, reset and disable the code; OpenAPI snapshots regenerated.
- [x] **Isolation.** Two learners join with the code and stay isolated; staff membership (D25, D36) unchanged.
- [x] Full offline suite, `python -m aimpro.generate --check`, `python -m services.api_common.openapi --check`, `python -m evaluation --check` and the studio checks pass.

Part 2:

- [x] **Studio members page.** Propose opening, see the code and the join link, reset and disable it.
- [x] **Students added by the teacher**, at once, under the learner grant, with no new policy version (replaces D25/D36 for `LEARNER`).
- [x] The seed (D15) opens its delivery; a browser test joins with the code.

**Done** in two parts: part 1 in PR #146 (handoff `docs/plans/handoffs/chat-34.md`),
merged as `9b9f66a`; part 2 in PR #147 (handoff `docs/plans/handoffs/chat-35.md`),
merged as `9e4320f`. Issue #141 closed.

### S13 — Learner app (M3)

**Goal.** A learner practises in the browser on an activated synthetic delivery.

**Scope.** My courses; a course view with its syllabus, material, activities
and exercises (D20);
practice screen with the Socratic coach (Socratic option b), exercises and
assessments; progress view. Choosing between alternative next exercises waits
for decision 1.

**Specification** (owner answers of 18 November 2026, Chat 36). The learner
app is served under `/learn/` on `127.0.0.1:58003`, its server forwarding the
Learner API paths to port 58002; the join link is
`http://127.0.0.1:58003/learn/join?code=…` and the dev realm's client
`alm-learner-api` registers the learner app's callback. The Learner API names
its own cookies (`alm_learner_session`, `alm_learner_login`), so the studio and
the learner app share the host name `127.0.0.1` without replacing each other's
session. Two parts: part 1 the app and its typed client, sign-in, the join page,
my courses and the course view (read only), the bundle check and a browser test
joining through the link; part 2 practice (attempts, the Socratic coach and the
Teacher as jobs), progress and the browser test from practice to a reviewed
evaluation. The stale rule for evaluation drafts stays as it is until the owner
has tried the app (part 2).

Part 2 (owner answers of 19 November 2026, Chat 37): practice lives on a page
per activity, linked from the course view, which stays read only; an attempt is
text only and submitted after a confirmation, one request id per text; a
question goes to the Socratic coach by default, with the activity as its
problem, and to the Teacher on a problem the coach holds only after the learner
confirms leaving the coach (an explicit switch); a running question is read
again every second until its job ends; My progress is a page per course with
the learner's attempts, applied evaluations, learning states and questions.
Chat 36 finding 2 (the studio's join link default) waits for D17.

The stale rule for evaluation drafts (D38, option B; Chat 38, 20 November 2026, three choices awaiting the
owner's confirmation): an evaluation draft stays applicable after joins and after attempts other than its own
learner's new attempt at the judged assessment activity; that attempt makes it stale, and the core says why; an
applied proposal of any kind, another learner's evaluation included, still does. The studio's proposal page shows
the reason before the decision, and again once the application was refused, with a link to "Attempts to evaluate".

**Acceptance.**

- [x] Browser test: practice, submission and a reviewed evaluation on the seed delivery (part 2: `e2e/practice.spec.ts`).
- [x] The learner build contains no authoring code (bundle check, part 1).
- [x] A learner joins the course with its code or link (S12b) before practising (part 1: the join page and `enrolment.spec.ts`).
- [x] My courses and the course view (D19, D20) in the browser (part 1).
- [x] The stale rule for evaluation drafts (Chat 29 finding 3): D38 (19 Nov 2026, option B), implemented in Chat 38: another learner's attempt, or the evaluated learner's attempt at another activity, leaves a pending evaluation draft applicable; the evaluated learner's new attempt at the assessment makes it stale ("the learner submitted a new attempt at this assessment"), as does any applied proposal; the studio's proposal page says so before the decision and links to the attempts to evaluate (`tests/test_enrolment.py`, `tests/services/test_learner_writes.py`, `review-model.test.ts`, `review.test.tsx`).

### S13b — Review and release readability

**Goal.** A teacher finds what to check and what to do next on the review and
release pages.

**Scope.** #125 (release views) and #134 (the next action on long review pages).
Labels and data first; any change to the structure of a page (where the decision
form sits, collapsing the policy preview) is agreed with the layout owner. S10's
rule that the policy preview is shown in full stays unless the owner changes it.

**Acceptance.** Agreed by the owner on 30 Nov 2026 (C3): the changes proposed in
#125 and #134, labels and data only. No change to the structure of a page: the
decision form stays where it is and the policy preview stays in full (S10).

- [ ] Release proposal, teacher view (#125): for each frozen part, its version,
  whether it was approved and applied, and a link to its own proposal; the frozen
  course structure (units, their activities with their instruction, assessments).
- [ ] Release page (#125): the same course structure in place of the list by
  metamodel type; a readable label for every record (`title`, `name`,
  `instruction`, `purpose`, …); ids and versions only under the technical details.
- [ ] Every review page (#134): one line near the top that says what to do and
  where ("Read the proposal, then record your decision at the end of this page."),
  with a link to the decision form.
- [ ] After "Propose the import" (#134): the next step in words before the policy
  preview ("Next: review and decide the import"), with its link.
- [ ] After a decision is recorded (#134): the message says that "Apply the
  change" is now at the top of the page.
- [ ] Build sections (#134): the heading or intro names the button of the step
  (e.g. "Propose the project"); the intro says that the agent writes the content
  and that the review comes when the job ends (the Evaluator shows no rubric
  before then).
- [ ] Tests: studio unit tests with records that have no `title` or `name`; a
  browser-test check that no raw id is shown as a label on the release pages and
  that the review page's top line links to the decision form.

### S13c — Guided practice with real agents

**Goal.** In a delivered course run with real agents, a learner asks the Socratic
coach or the Teacher from an activity page and gets an answer, on the activities
where the teacher allowed that help; when a question cannot be answered, the
learner and the operator see why. Then the owner's live check C2 can run again.

**Why now.** Found in the live SE-AI run of 30 Nov – 1 Dec 2026 (C2): the coach
and the Teacher always failed from an activity page (#161). `authorize_plan`
admits an activity only when its intent equals the role's
(`learning/planning.py:175`), and no activity has intent `SOCRATIC_GUIDANCE`, so
the coach cannot answer from any activity and the Teacher only from `EXPLAIN`
ones. D39's direct plan gives up on the same mismatch. The synthetic worker does
not go through the rule, so the tests did not catch it. C2 waits for this step.

**Scope.** As D45 decides. Issues #161, #162, #170.

- #161: a question's activity whose intent differs from the role's is the
  question's context, not the task of the step, in `authorize_plan`, in D39's
  direct plan and in the Lead's prompt (`agent_system/orchestrator.py`).
- D45: the teacher's choice per activity of the help a learner may ask (the
  coach, the Teacher, both, none), from the studio's list of the course's
  activities, as a reviewed proposal frozen in the release; the runtime and the
  learner app honour it. Where it lives in ALM is written here before the code:
  existing ALM 1.0 fields if possible; an ALM change goes back to the owner.
- #162: a refused plan is recorded with its reason and shown as such, not as a
  transient failure ("Ask it again in a moment").
- #170: `examples/se-ai/stack.sh` also starts the Learner API (58002) and the
  learner app (58003) with `VITE_ALM_LEARNER_APP_URL`, checks the four ports
  before creating the state; the README's script follows the M3 path (course
  code, join, practice and progress in the learner app).

D42's support activities per lesson (S19, M4) stay as they are; this step does
not build the agent catalogue.

**Acceptance (to be refined when D45 is accepted).**

- [ ] An offline reproduction with synthetic data and a plan that goes through
  `authorize_plan` as a real one does: a coach question and a Teacher question
  from a `PRACTICE` activity and from an `ASSESS` activity. It fails today with
  "Plan omits a requested activity" or "Activity intent does not match task" and
  passes after the fix, through the D39 direct plan and through the Lead.
- [ ] The teacher sees the course's activities in the studio with the help
  allowed on each, changes it, reviews and applies the proposal; the release
  freezes it. Defaults as D45 says.
- [ ] A question for a help that is off gets a fixed message and no model call;
  the learner app shows only the helps that are on.
- [ ] A refused plan's reason is in the question's record and the learner app
  says that the question was refused, not to ask again.
- [ ] `examples/se-ai/stack.sh` starts the learner side; the README describes
  the M3 run. Checked by starting the stack without a model call.
- [ ] `./aim check baseline` passes; synthetic data only, no model call.

### S13d — Token and latency budget

**Goal.** Bound the input tokens and the wall time of the authoring jobs and of
a learner question before M4 adds more agents: the Lead reviews from what it
needs, the designers get only the units they write, and a learner question runs
on a minimal context, with a regression test per budget.

**Why now.** The owner's live SE-AI run that closed C2 (31 December 2026, #191)
used about 1.78M input and 67k output tokens (≈6.3 USD) for one course. The Lead
makes 64% of the input (11 calls, 1.14M tokens) while writing under 1.2k tokens
per call, and its prompt grows with the applied packages, to ≈224k per call at
the Teacher and the Trainer. A learner question costs ≈18k input tokens and
takes 16–48 s, half of it in the Lead's SemanticReview, for every learner and
every question. S19 and S19b add agents, so the cost grows unless it is bounded
first. D46 (option A) puts this step right after C2 and before S19 and S20; the
owner made it high priority.

**Scope.** As D46 decides. Issues #191 and #163 (#163's Lead planning scope is
part of #191).

- Measure first: what makes up each prompt (learning data, specializations,
  resources, earlier packages, the brief) on a synthetic course of SE-AI's size,
  offline, by counting prompt sizes; no model call.
- Authoring: the Lead reviews from ids, intents and summaries, not the full
  learning data and packages; the designers get per-unit context (the Teacher
  the `EXPLAIN` units, the Trainer the practice units); earlier packages
  (assessments, Teacher content) go by reference; the fixed part shared by the
  designer, the Lead and the later jobs of a project is cached by the provider
  where it supports prompt caching.
- Runtime: a learner question runs on a minimal context (the activity, its
  resources, the learner's last questions on it) with D39's direct plan when it
  names one activity; a light review instead of the Lead's full SemanticReview
  on every answer, with the deterministic checks kept; Haiku for the Socratic
  coach; an output limit, and the answer streams or the learner app shows
  progress so the first visible text does not wait for the review.
- `max_context_chars` stays the guard; the prompt size per call is recorded as
  today (`provider.call`, `plan.decided`).

A change of the configured models beyond the coach's profile that D46 names, a
change of an agent's role, or a budget that cannot be met without losing a
check goes back to the owner with `./aim propose`.

**Acceptance.**

- [ ] The prompt sizes per job and per question, before and after, measured
  offline with synthetic data of SE-AI's size and recorded in the handoff.
- [ ] The budgets D46 proposes hold, each with a regression test on that course
  that fails when a prompt exceeds it: a learner question (coach or Teacher)
  under 10k input tokens across all its model calls, with the direct plan on a
  single activity; no Lead call over 30k input tokens in an authoring job; the
  Teacher and the Trainer jobs each under half of today's input (≈330k); the
  prompt does not grow with the applied packages beyond what the reviewed units
  need.
- [ ] The first visible text of an answer does not wait for the review
  (streaming or progress in the learner app), checked in the browser tests.
- [ ] Quality kept: the offline suites (`python -m evaluation --check`, both
  planning modes) and the existing tests pass unchanged.
- [ ] `./aim check baseline` passes; synthetic data only, no model call. The
  next owner live run compares times and tokens with the table of #191.

## Plan of 23 December 2026: teacher-led course (M4) and delivery flow (M5)

**Owner direction (23 Dec 2026).** A teacher who is not an AI expert, with for
example a biology course, keeps their own syllabus and lessons and builds a
course in which AI is the support: it decorates the lessons, inside a context
the teacher defines. The teacher inserts their own material and creates the
lessons with it. Separately, the partner's LPMN (a BPMN-like language for the
flow of a delivered course) is analysed before any integration; it must not
force a redesign of the prototype.

**Owner direction (29 December 2026).** Three points are fixed and the
investigations compare only how to do them:

- *Course content (D40).* The teacher adds the elements typical of their course
  (for example a biology or a software engineering course); the course includes
  them plus a set of materials the Curator suggests, each accepted or refused by
  the teacher.
- *Use of the material (D41).* For each material, the teacher's and the
  Curator's alike, the teacher decides whether the agents may use it (for
  example for copyright). An excluded material never reaches a model.
- *AI support (D42).* The teacher is not an AI expert: they switch on, from a
  catalogue in plain words, the agents that support the course: the Socratic
  coach, the Trainer, the Teacher, a Synthesizer (lesson summaries), a Mind map
  agent, and more later. Synthesizer and Mind map are new roles.

**What this changes.** ALM is already subject-agnostic. What is bound to
AIM-PRO is the authoring path: every syllabus unit needs an AIM-PRO target,
practices and corpus citations (`aimpro/syllabus.py`), sources come only from
the WP3 corpus, and the generators write from the Curator's syllabus. M4 adds
a second entry point, the teacher's own course, and keeps the AIM-PRO path
unchanged.

**Milestones** (in `steps.json`, added with `./aim add`).

| Milestone | Result |
| --- | --- |
| M4 | A teacher-led course: a synthetic biology course built from the teacher's syllabus, lessons and material, with the AI support the teacher declared per lesson, released and used by a learner |
| M5 | Delivery flow: the learner sees what is available next and what is needed to pass, decided by ALM (with LPMN only as D43 decides) |

**Decisions to take first.** Each has a brief and an investigation that an
agent can run now (`./aim agent I<n>`); the agent proposes, the owner accepts.

| Decision | Investigation | Question | Blocks |
| --- | --- | --- | --- |
| D40 | I1 | The teacher's own course elements plus the Curator's suggestions as the start of a course, without the AIM-PRO export; where suggestions come from with no WP3 corpus; whether D16 is answered and S14 superseded | S16, S17b, S18; S14 |
| D41 | I2 | The teacher's lesson material as sources, with the teacher's flag on whether the agents may use each material | S17, S17b |
| D42 | I3 | The catalogue of support agents the teacher switches on for the course, and where it lives in ALM | S19, S19b, S20 |
| D43 | I4 | The delivery flow: ALM-native, the LPMN engine, or both; evidence in [D43-lpmn-notes.md](investigations/D43-lpmn-notes.md), overview in [aimpro-alm-lpmn-vision.md](../architecture/aimpro-alm-lpmn-vision.md) | S21, S22 |

I1, I2, I3 and I4 are independent and can run in parallel. I1–I3 share two
synthetic courses, written as test data in I1: biology and software
engineering (each a syllabus of four to six lessons and two or three short
lesson documents, written for the prototype; no real course material).

**Steps** (in `steps.json`, added with `./aim add`; the size is the complexity
for the routing table).

| Step | Result | Depends on | Size |
| --- | --- | --- | --- |
| S16 | Teacher-authored course structure: a course created without an AIM-PRO export, its phases and lessons written or imported by the teacher, reviewed and applied | D40 | L |
| S17 | The teacher's lesson material: upload, text extraction, review, the agent-use flag per material, and use by the agents as sources | D41; S16 for lessons to attach to (an AIM-PRO course works without it) | L |
| S17b | The Curator's suggested materials for a teacher-led course, per lesson, each accepted or refused by the teacher and flagged as in S17 | D40, S17 | M |
| S18 | Lesson content by the teacher: explanations, exercises and assessments written by hand per lesson, with the checks of the generated content | S16, S17 | M-L |
| S19 | AI support of the course: the catalogue of support agents in the studio, switched on by the teacher, and agent proposals that decorate a lesson inside it | D42, S18 | L |
| S19b | New support agents: Synthesizer (lesson summary) and Mind map (concept map of a lesson), with their output kinds, checks and learner view | D42, S19 | L |
| S20 | The runtime honours the agents the teacher switched on; the learner sees what the AI can help with — **milestone M4** | S19, S19b | M-L |
| C4 | Owner check: the synthetic biology course end to end in the studio and the learner app (synthetic model responses; a live run only with the owner's authorization) | S20 | owner |
| S21 | Delivery flow v1, as D43 decides — **milestone M5** | D43 | M-L |
| S22 | Only if D43 chooses it: offline export of released synthetic courses to LPMN, profile checks and simulation | D43, C5 | M |
| C5 | Owner check: the partner's answer on the ALM profile of LPMN (D43 notes §4) | — | owner |

Order: I1–I4 in parallel → S16 → S17 → S17b → S18 → S19 → S19b → S20 → C4. S21 can start once
D43 is accepted, independent of M4. If D40 answers D16, the owner skips S14.

### S14 — Scenario input independent of the AIM-PRO export

Skipped by the owner on 29 December 2026: D40 (option A) answers D16, and S14 is superseded by S16, where the
teacher writes or imports the course structure without an AIM-PRO export.

### S16 — Teacher-authored course structure

**Goal.** A teacher creates a course from their own syllabus, in a subject
outside AI literacy, without an AIM-PRO export, and the course has its phases,
lessons and learning outcomes in the teacher's words.

**Scope.** As D40 decides: the studio form and/or the import of the teacher's
syllabus document, a syllabus kind with no AIM-PRO target, practice or corpus
citation, the course's topics and outcomes, the comparison with the previous
version (as S09b), and the course overview. The AIM-PRO path is unchanged.
The synthetic biology and software engineering courses of I1 become seeds of
the synthetic demo data (D15). The Curator's suggestions are S17b.

**Acceptance (to be refined when D40 is accepted).**

- [ ] A course is created in the studio without an upload; the teacher writes
  or imports a structure of phases and lessons with title, purpose and outcomes;
  it is a proposal the teacher reviews, decides and applies; the overview shows it.
- [ ] A teacher's revision is compared with the applied structure, lesson by
  lesson, as for the Curator's syllabus.
- [ ] Project initialization, release and import (S10) accept a teacher-led
  course, or the step lists what they refuse and why.
- [ ] The AIM-PRO path of S09a–S09d passes its tests unchanged.
- [ ] Tests: core unit tests for the new kind and its checks; API tests; a
  browser test on the synthetic biology seed. No model call.

### S17 — The teacher's lesson material

**Goal.** The teacher uploads their slides, handouts and notes, attaches them to
lessons, and the agents use them as sources, as the WP3 corpus is used today.

**Scope.** As D41 decides: accepted file types and limits, text extraction,
provenance and licence declared by the teacher, the teacher's flag on whether
the agents may use each material, the teacher's review before any agent uses
the material, citations by the agents, and the material in the
delivery's reviewed bindings.

**Acceptance (to be refined when D41 is accepted).**

- [ ] Upload with fixed refusal messages (type, size, unreadable text); the
  material is a proposal the teacher accepts before use.
- [ ] A generator job on a teacher-led course cites the teacher's material with
  exact resource versions; no WP3 call is needed.
- [ ] A material the teacher excluded from the agents never appears in a
  model request, in preparation or in delivery (a test inspects the requests).
- [ ] In LEARNING a runtime request reaches the material only through the
  delivery's bindings.
- [ ] Tests with synthetic documents only; no model call (synthetic responses).

### S17b — The Curator's suggested materials

**Goal.** For a teacher-led course the Curator suggests, per lesson, materials
that complement the teacher's own, and the teacher accepts or refuses each one.

**Scope.** As D40 decides, including where the suggestions come from when there
is no WP3 corpus. A suggestion is a proposal; an accepted one becomes a material
of the course with the agent-use flag of S17 (by default as D41 decides).

**Acceptance (to be refined when D40 and D41 are accepted).**

- [ ] A suggestion job proposes materials for one lesson with provenance and
  licence; nothing enters the course without the teacher's decision.
- [ ] A refused suggestion is not proposed again for the same lesson.
- [ ] Tests with a synthetic catalogue and synthetic model responses; no live
  run and no web call.

### S18 — Lesson content by the teacher

**Goal.** The teacher writes the content of a lesson by hand (an explanation,
an exercise, an assessment with its rubric) and it is checked like generated
content.

**Scope.** Editors in the studio for the existing kinds (TEACHER_CONTENT,
TRAINER_CONTENT, ASSESSMENT), per lesson, recorded as the teacher's proposals
(D27) and passing the same checks as the generators' output; content may cite
the teacher's material (S17).

**Acceptance.**

- [ ] A lesson's explanation, exercise and assessment are written in the studio,
  checked, reviewed and applied; a check failure is shown in words the teacher
  can read.
- [ ] The release and the learner app show them as they show generated content.
- [ ] Tests: core, API and studio; a browser test on the biology seed.

### S19 — AI support of the course

**Goal.** The teacher, who is not an AI expert, switches on from a catalogue in
plain words the agents that support the course (Socratic coach, Trainer,
Teacher; Synthesizer and Mind map in S19b), and can ask the agents to propose
additions to a lesson inside what is switched on.

**Scope.** As D42 decides: the catalogue in the studio (per course, with a
per-lesson exclusion if D42 says so), its record in ALM, its review, and
generator jobs (Teacher examples, Trainer exercises, Evaluator
items, Socratic questions) restricted to the lesson, its material and the
declaration. Each addition is a proposal.

**Acceptance (to be refined when D42 is accepted).**

- [ ] The teacher switches agents on and off without writing a prompt; the
  choice is a reviewed part of the course and is frozen in the release.
- [ ] A generator job on one lesson receives the declaration and the lesson's
  material as untrusted data and nothing outside them; its output is refused by
  the checks when it uses a role or material the declaration excludes.
- [ ] Tests with synthetic model responses; no live run.

### S19b — New support agents: Synthesizer and Mind map

**Goal.** Two new agents in the catalogue: the Synthesizer writes the summary of
a lesson, the Mind map agent writes a concept map of a lesson, both from the
lesson and its allowed material only.

**Scope.** New roles in the runtime's role contracts, their output kinds (a
summary; a mind map as nodes and links), their checks, their workers' prompts,
their generation in preparation (proposals the teacher reviews) and on a
learner's request in delivery, and their view in the learner app.

**Acceptance (to be refined when D42 is accepted).**

- [ ] Each agent is in the catalogue with a description in plain words; switched
  off, it is never planned.
- [ ] A summary and a mind map cite the lesson's material and refuse anything
  outside it; malformed output is refused by the checks with a fixed message.
- [ ] The learner app shows a mind map readably on a phone.
- [ ] Tests with synthetic model responses; no live run.

### S20 — The runtime honours the support of a lesson (M4)

**Goal.** A learner of the teacher-led course sees, per lesson, what the AI can
help with, and the agents help only within it.

**Scope.** The learner app's lesson view; learner requests on an activity of the
lesson (D39 plan) restricted to the roles and material the declaration allows;
a request outside it gets a fixed answer, never a model call.

**Acceptance.**

- [ ] The lesson view lists the agents the teacher switched on, in plain words.
- [ ] A request for an excluded role is refused before planning, with a fixed
  message; an allowed request reaches only the lesson's bound material.
- [ ] Tests: core and API with synthetic responses; a browser test of the
  biology course from join to a supported practice.

### S21 — Delivery flow v1 (M5)

Specified when D43 is accepted. Whatever the option, ALM keeps working unchanged
when no flow engine runs, and learning state is never written by the flow.

### S22 — LPMN export and simulation

Only if D43 chooses it, and after C5. Specified then.

## Chat prompts

`./aim prompt SNN` writes the prompt for the next chat of step SNN, for any
coding agent (`--tool claude|codex|chatgpt|generic`; `--inline` adds the shared
files for tools that cannot read the repository). It includes the step section,
the decisions it depends on, the previous handoffs, the standing limits and the
harness commands to claim, hand off and publish. Paste it into the new chat.
