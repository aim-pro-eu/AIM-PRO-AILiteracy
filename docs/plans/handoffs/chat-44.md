# Chat 44 handoff — S16 Teacher-authored course structure: a course created without an AIM-PRO export, i

Date: 2 January 2027. Base: `main` at `046e398`. Agent: claude.
Step: **S16** of the [prototype roadmap](../prototype-roadmap.md). Issues: #205.
Branch `feat/s16-teacher-authored-course-structure`.

## Summary

Part 1 of S16 (issue #205) on branch feat/s16-teacher-authored-course-structure: the teacher syllabus kind (learning/teacher_syllabus.py: draft, checks with fixed texts, outline import without a model, ALM mapping, comparison by lesson key, propose/view/resolve), project initialization and revision without SOURCE with required kinds derived from the lessons' activities (owner choice, 2 January 2027), a clear refusal by the generators, the API module teacher-syllabus (API 0.19.0, OpenAPI snapshot and TS client regenerated), the two teacher-led courses in the synthetic seed, docs in docs/architecture/role-applications.md.

## Baseline verified before any change

`./aim check baseline` on `046e398` (the worktree right after `./aim claim S16`): harness selfcheck, AIM-PRO
contracts, OpenAPI snapshots, evaluation and the Python offline suite (552 s) passed. The five npm checks were
not run: the new worktree had no `apps/node_modules`. After `npm ci --ignore-scripts` (same `package-lock.json`
as `main`) they all pass in the runs below. No difference from the chat-43 handoff.

## What was built

Part 1 of 2. Commits `49e4216`, `deb1864`, `4b12668`, `9fa03f5` on `feat/s16-teacher-authored-course-structure`.

- `learning/teacher_syllabus.py` (new). `TeacherSyllabusDraft` holds the title, audience, language, description
  and the phases and lessons. A lesson has a key, a title, a purpose, its `planned_intents` and its outcomes.
  - Checks, with fixed texts: unique and well-formed lesson keys; no activity or outcome listed twice in a lesson;
    at most 96 lessons. Pydantic enforces at least one lesson per phase and one activity and one outcome per
    lesson.
  - `parse_outline` reads the layout of `examples/teacher-led/README.md` without a model. An error names its
    line, never the text.
  - `candidates` maps onto unchanged ALM entities: Topics, LearningOutcomes, UNIT in PHASE in root PHASE,
    LearningDesign with a `teacher-syllabus-link`, DomainModel, and the updated context root.
  - `compare` pairs lessons by key, with a `phase` field for a lesson that moved.
  - `propose_syllabus` replays by request id; the checks, the proposal and the result share one write
    transaction.
  - `proposal_view`, `applied` and `design_kind` read proposals back. `resolve_artifact` proves the application
    through `review_receipt`.
- `learning/projects.py`:
  - `_initialize` dispatches on the syllabus payload. `_teacher_selection` selects the syllabus alone, without
    `SOURCE`, with `required_kinds` = `SYLLABUS` plus the content kind of every planned activity (owner choice in
    chat, 2 January 2027: "From the lessons' activities"). EXPLAIN gives TEACHER_CONTENT, PRACTICE gives
    TRAINER_CONTENT, ASSESS gives ASSESSMENT.
  - A project revision that selects a new applied teacher syllabus recomputes them.
  - `approved_project_syllabus` refuses a teacher-led project with `TEACHER_LED_GENERATORS`.
  - The AIM-PRO branch is unchanged.
- `learning/service.py`: `propose_teacher_syllabus`, `teacher_syllabus_proposal`.
- `services/authoring_api/teacher_syllabus.py` (new module `teacher-syllabus`, API 0.19.0):
  - `POST …/teacher-syllabus-outlines` records nothing;
  - `POST …/teacher-syllabus-proposals`;
  - `GET …/teacher-syllabus-proposals/{id}`.

  The OpenAPI snapshot and `apps/packages/api-client/src/generated/authoring.ts` are regenerated.
- `tests/seed.py`: `teacher-biology` (structure applied by `admin`) and `teacher-software-engineering`
  (structure pending); the manifest gains `teacher_courses`.
- Tests:
  - new: `tests/test_teacher_syllabus.py` (outline, checks, comparison, lifecycle, replay, authority, project
    initialization and revision, the refusals) and `tests/services/test_authoring_teacher_syllabus_api.py`;
  - extended: `tests/test_seed.py`, the context list of `tests/services/test_authoring_courses_api.py` (the seed
    has two more contexts), and the module and endpoint lists of `test_api_contexts.py` and
    `test_api_openapi.py`;
  - refactored: `CoursesApiCase` was extracted from `CoursesApiTest`, and its tests are unchanged.

  The AIM-PRO syllabus tests are not touched.
- Docs: `docs/architecture/role-applications.md`, section "Teacher-authored course structure (S16, part 1)" and the
  seed table.

Acceptance, as of part 1:
- Structure written or imported, proposed, decided and applied by the teacher: done in the core and the API. The
  studio form and the overview are part 2.
- Revision compared lesson by lesson: done in the core and the API; part 2 shows it.
- Project initialization, release and import: initialization is accepted. The generators refuse, because they
  need a Curator syllabus with WP3 sources (S18/S19). The release refuses, "Project has missing or stale authoring
  artifacts", until the content kinds exist (S18). So the delivery import has nothing to import yet. Each refusal
  is tested in `test_a_project_starts_from_the_applied_structure_without_a_source`.
- AIM-PRO path unchanged: its tests pass unchanged in the full suite.
- Tests: the core and API tests are done; the browser test on the biology seed is part 2.

## Verification

./aim check baseline: all checks pass (Python offline suite 1495+ tests in 550 s; npm check:client, typecheck, test, build, check:bundle).

## Findings

1. Each applied structure appends its DomainModel to the context's `models` and keeps the previous one, as the
   Curator's syllabus does. The overview reads the current design, so nothing shows the old lessons, but
   `active_domain()` still holds them. Not changed here; worth a look before S18 reads lessons by model.
2. The browser tests were not rerun against the seed with its two new contexts. The course list in the studio
   now shows them to `admin`. To check in part 2.
3. Proposed roadmap change, not applied (working protocol rule 9). S16's acceptance still says "to be refined when
   D40 is accepted". The refinement would record the required kinds rule and the refusals listed above.

## Open decisions

None proposed. One owner choice was made in chat on 2 January 2027: a teacher-led project's required kinds follow
the lessons' activities.

## Next step

Chat 45, S16 part 2 on the same branch: the studio form and outline import (create course without upload, write or import the structure, propose), the teacher view of a teacher syllabus proposal with both comparisons on the proposal page, the course overview section for a teacher syllabus (features/course/course.ts reads only aimpro-syllabus today), the browser test on the teacher-biology seed; rerun the existing browser tests against the new seed; then ./aim pr S16 after the owner agrees.

## Update 2027-01-02 15:09 (claude)

- Done: Part 2 (studio): structure page (outline import or form, propose, revise from ?from=), teacher view of a structure proposal with the lesson-by-lesson comparison, course overview and teacher-led build page, link from a new course's build page; vitest structure.test.tsx (8 tests); browser test apps/e2e/structure.spec.ts; docs role-applications.md section Studio. Baseline 2027-01-02 after c689290: all checks pass (Python 570 s; npm check:client, typecheck, test 256, build, check:bundle). Browser tests not run locally (the running Keycloak's client secret is unknown here): they run in the CI job browser.
- Next: Check the CI job browser on PR #206 (structure.spec.ts and the existing specs with the two new seed contexts), then mark the PR ready and run ./aim review S16 --pr 206 after the owner's go-ahead. S17/S18 lift the generator and release refusals.
