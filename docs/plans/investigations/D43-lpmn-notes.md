# D43 notes: LPMN draft 5 compared with ALM and with the AIM-PRO metamodels

Chat 39, 23 Dec 2026. Input for investigation I4 (D43). Evidence, not a decision.

**Sources:** `aim-pro-eu/LPMN` at `1dc67da` (22 Dec 2026): `docs/lpmn-metamodel.md`, `docs/lpmn-runtime.md`,
`docs/lpmn-api.md`, `docs/examples/SCN01-lpmn.yaml`, `rennes-demo-scenarios/SCN01.yaml`,
`jjodel/metamodel/lpmn-metamodel.jjscript`, `.specify/memory/constitution.md`, `docs/old/v1/alm-lpmn-comparison.md`.
On our side: `main` at `7384f35`, `examples/lpo-ai/LPO-AI.megamodel.json` (the AIM-PRO metamodels of 4 Nov 2026).

## 1. What LPMN is

- A YAML notation with a typed expression language and Coloured Petri Net semantics: structured blocks (`if`,
  `parallel`, `choice`, `forEach` over people or groups, `repeat … until`), prerequisites with `onUnmet` handlers
  (remediation, `jumpTo`), `wait`, `timeout`, artifacts, effects on a state schema, and `adaptive` activities whose
  fragments are generated at run time.
- A Python engine (`src/engine/lpmn_engine`, pyyaml only, Python ≥ 3.13) with its own store and snapshots, a gateway
  (work items, commands, events, routes, permissions, clock), an HTTP binding and a trainer console.
- Tested in simulation (350 simulated courses, restarts, malformed input, load). In its own words: "Real external
  systems were not tried", and no trainer has used the console (`docs/lpmn-api.md` §10).
- ALM is foreseen as one adapter that "asks for a human decision" and follows facts (`docs/lpmn-api.md` §7, §10).
- Five drafts between 4 and 22 Dec 2026. The constitution makes the LPMN specification the authority for every
  implementation.

## 2. Where it diverges from ALM

The partner's own analysis of 5 Dec (`docs/old/v1/alm-lpmn-comparison.md`) recommended "LPMN as ALM's process
layer" and listed six conflicts with resolutions. Draft 5 takes up none of them, and the analysis is archived as
non-normative.

| Point | ALM | LPMN draft 5 |
| --- | --- | --- |
| Who changes what a learner has acquired | evaluation → rule → human decision | effects write `member.mastery[...]` from scores (SCN01 l. 232–296, SCN02) |
| Generation at run time | every design change is a proposal a person decides | `adaptive` fragments are generated, validated and run without a human decision |
| Logic | three-valued (UNKNOWN ≠ false) | two-valued; null counts as false |
| `TRAINER` | an agent role | a human role |
| References | exact and versioned; releases frozen | names only; no link to ALM entities |
| State | the ALM store is the only authority | its own store |
| Product | studio, learner app, Keycloak, trusted policies | trainer console, gateway permissions |

YAML with expressions is not something a teacher writes: LPMN does not answer D40–D42; at most it is a target
format generated from the studio.

**What it offers us.** No component of ours computes what is available next (the learner app shows the tree;
`completionRule` and `Prerequisite` are unused by the app; `learning/rules.py` has three handlers). Its work-item
contract is a clean seam for loose coupling, and ALM's PHASE/UNIT tree is a strict subset of its blocks, so an
export from ALM is mechanical.

## 3. Distance from the AIM-PRO metamodels

The AIM-PRO export (5 packages, 54 classes: Competencies, Resources, iSQD, Activities, Certification Design) says
what is taught and why. LPMN (one package, 38 classes) says how a course runs. The LPMN JjScript neither imports nor
extends any AIM-PRO package (`docs/old/v2/aim-pro-extension.md` is a stub); it redeclares thin copies.

| Concept | AIM-PRO | LPMN | Lost |
| --- | --- | --- | --- |
| Competency | category, KSA, proficiency, HE/SME/VET relevance, source frameworks | name, title, parent | all but the name |
| Learning target | description, context, competencies, resources, strategy | `Goal`: one competence, a numeric target in [0, 1], Bloom level | context and resources; the threshold and Bloom are not in AIM-PRO |
| Strategy | 4 iSQD families with 22 typed practices | a label | the iSQD taxonomy (only in titles, "Familiarization (S1)") |
| Activity | iSQD practices; assessment items | `Activity` with LECTURE, EXERCISE, ASSESSMENT, … | same word, three meanings |
| Resource | OER provenance, content, competencies | URI and type | provenance, content, links |
| Prerequisite | on competency clusters, 4 kinds | a Boolean expression with an optional goal | the kinds |
| Assessment | blueprints, pass rules, evidence types, items | ASSESSMENT type with outputs and effects | almost all |
| Scenario, persona, task | yes | none (description fields) | all |

The Rennes LPMN models are hand translations of the iSQD scenarios. In SCN01 the single AIM-PRO competency D04 and
its learning target become two new competences `D04_choices` and `D04_construct` with `targetLevel: 0.6`, none of
which exists in the catalogue.

**Partner's answer (23 Dec 2026):** design uses the AIM-PRO metamodel (competencies, resources, …); the process
definition copies into LPMN only what it needs.

## 4. Draft ALM profile of LPMN (not sent; the owner decides whether and how)

The version for the partner, checked against LPMN `3343205` (owner check C5), is
[D43-lpmn-profile-proposal.md](D43-lpmn-profile-proposal.md). It adds the P4 pattern
(`jumpTo` the activity itself, `maxAttempts: 1`, `exhausted: PROCEED`), names ALM's human roles for P7, and asks
five questions.

The idea: rules over constructs LPMN already has, with at most two small additions, and no change to the ALM
contract. **LPMN decides what can happen next; ALM decides what is true.**

1. **P1. Copy only what the process needs, and keep the trace.** Traced (every copied competence, goal, strategy,
   resource and prerequisite names its AIM-PRO or ALM source with version); derived from the released design, not
   written again, and adding no domain concept the design lacks; complete for what decides execution (prerequisite
   kinds, accepted evidence).
2. **P2. Achievement is read, never written.** No effect on `mastery`. An assessment's work item is completed by
   the ALM adapter only after a person has applied the evaluation, with ALM's result as an optional output.
3. **P3. Unknown is not false.** ALM-sourced outputs are `T | null`; every condition that reads one handles
   `null` explicitly (typically a diagnostic path).
4. **P4. Prerequisite kinds are kept.** `MANDATORY` blocks; `RECOMMENDED` advises and starts anyway. To check:
   whether draft 5 can say "advise, then start" (an `onUnmet` without `jumpTo` continues *after* the activity,
   which skips it; `exhausted: PROCEED` is the closest construct).
5. **P5. No run-time generation in profile v1.** Later only inside an envelope a person approved in ALM, each
   fragment recorded as a proposal.
6. **P6. Agents are ALM's.** `AGENT` work items are served by the ALM request cycle with ALM's roles and output
   contracts; an agent never completes an assessment.
7. **P7. No role clash.** `TRAINER` is not used for a person; `LEARNER`, `INSTRUCTOR` (or ALM's human roles).
8. **P8. One source of truth.** ALM owns people, enrolment, content, evidence, evaluations and learning state; the
   engine keeps only its marking, keyed by opaque subject keys and content URIs, rebuildable from ALM's facts.
9. **P9. Integration only through the gateway**, with existing commands: activation → `course.start`; join →
   `course.enrol` + `person.link`; `work.opened` → available in the learner app; attempt → `work.contribute`;
   applied evaluation → `work.complete`; `AGENT` → an ALM request. The trainer console stays a development tool.
10. **P10. A frozen, versioned profile**, one pinned LPMN tag and profile version per ALM release.

Profile v1 contains `sequence`, `if`, `repeat … until`, `choice` by a learner, `requires` with `onUnmet`,
activities with performers optionally assisted by ALM agents, `duration`, `timeout`, `wait`, `forEach` over people.
It leaves out `adaptive`, `forEach` over groups (until ALM records groups), `invokes` and physical resources.

Proposed joint plan: 0 agree the profile in the LPMN specification; 1 profile checks in `check_v5.py`; 2 offline
export of released synthetic courses, validation and simulation; 3 read-only shadow mode through the gateway;
4 availability shown in the learner app behind a per-course switch. Steps 0–3 do not touch ALM's runtime.

## 5. Tracking LPMN

The owner asked (29 Dec 2026) to follow the evolution of `aim-pro-eu/LPMN`. At the start of any chat on D43, S21,
S22 or C5, compare the last reviewed commit with `main` and add an entry below when something changed:

```bash
gh api repos/aim-pro-eu/LPMN/compare/<last reviewed>...main \
  --jq '.commits[] | .sha[0:7] + " " + .commit.author.date[0:10] + " " + (.commit.message | split("\n")[0])'
```

**Last reviewed: `3343205` (27 Dec 2026).** Checked again on 30 Dec 2026: no new commits.

### 29 Dec 2026: `1dc67da` → `3343205` (4 commits, 26–27 Dec)

- **The API is no longer part of the specification.** Constitution v2.0.0 (`230113e`) drops `docs/lpmn-api.md`
  from the normative documents; only the metamodel, notation, expressions and runtime remain. Code may now change
  the gateway API without a specification amendment. For us: the integration contract (profile P9, gateway
  commands and events) is less stable than the language; profile rule P10 (pin an LPMN tag per ALM release) matters
  more, and the profile should name the gateway version it relies on.
- **Our repository was a submodule of LPMN, now removed** (`8fc5743`): `alm` pointed to
  `aim-pro-eu/AIM-PRO-AILiteracy` at `7384f35` (our `main` of 23 Dec). The partner has looked at our code; nothing
  in LPMN depends on it now.
- **Feature 004, a simple programming interface** (`specs/004-simple-client/`, draft): one client for adapters
  (refusals as errors, retries, held commands, event feed), a local engine for Python programs without a server
  (`src/engine/lpmn_local.py`), and five additive API amendments (optional actor for single-agent work, optional
  rules in `model.save`, uniform work item keys, structured details for refused `course.start` and `course.enrol`,
  documented limit and performer). For us: the local engine is the natural tool for S22 (offline simulation of
  exported courses, no server), and the client shapes what an ALM adapter would look like in stage 3.
- No change to the points of §2: mastery is still written by effects, `adaptive` generation still needs no human
  decision, logic is still two-valued.
