# Teacher-led synthetic courses

Two small courses outside AI literacy, written for the prototype as test data for the teacher-led course
(milestone M4; decisions D40, D41, D42). They are synthetic: no real course, syllabus or textbook was copied.
There is no AIM-PRO export and no WP3 corpus behind them.

| Course | Outline | Material |
| --- | --- | --- |
| Cell biology for first-year students | [biology/outline.md](biology/outline.md) | handout for lesson 1, handout for lesson 3, slide notes for lesson 4, one excerpt marked as a copyrighted textbook chapter |
| Introduction to software engineering | [software-engineering/outline.md](software-engineering/outline.md) | notes for lesson 1, exercise sheet for lesson 4 |

## Outline format

Each `outline.md` is what a teacher writes about their own course, in a fixed plain layout that a person reads
and a test parses without a model:

- `# <course title>`, then `Audience:` and `Language:` lines and a short description;
- `## Phase <n>: <title>` for each phase, in order;
- `### Lesson <n>: <title>` for each lesson of a phase, numbered across the course, followed by
  - `Purpose:` one sentence in the teacher's words,
  - `Activities:` one or more of `explanation`, `practice`, `assessment` (comma separated),
  - `Outcomes:` a bullet list, one learning outcome per line.

## Material format

Each material file starts with a header of `Key: value` lines, then a blank line and the text:

- `Title`, `Lesson` (the lesson number it belongs to), `Kind` (handout, slide notes, notes, exercise sheet,
  textbook excerpt), `Author`, `Licence`;
- `Agent use`: what the teacher declares for the agents, `allowed` or `excluded` (the flag of D41). The
  textbook excerpt is `excluded`: its text is an invented placeholder, but the tests treat it as copyrighted
  material that must never reach a model.

## Who uses these files

- I1 (D40): the experiment and the evidence of the brief `docs/plans/investigations/D40.md`.
- I2 (D41) and I3 (D42): the same two courses, so the three decisions are measured on one version of the data.
- S16–S19: seeds of the synthetic demo data (D15) and of the browser tests. Change these files only in a step
  that says so, and keep them synthetic.
