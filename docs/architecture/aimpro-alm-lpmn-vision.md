# AIM-PRO, ALM, Studio and LPMN: vision and interaction flow

Working draft, 29 December 2026. Audience: project collaborators and partners
who need to see how the AIM-PRO metamodels, the prototype (ALM and the studio)
and the partner's LPMN fit together, who specifies what, and how the
integration is engineered. This is a proposal: the delivery flow is decided by
D43 (`docs/plans/investigations/D43.md`), and the evidence on LPMN is in
[D43-lpmn-notes.md](../plans/investigations/D43-lpmn-notes.md). The plan that
implements it is the section "Plan of 23 December 2026" of the
[prototype roadmap](../plans/prototype-roadmap.md).

## 1. Four parts, four questions

| Part | Question it answers | Who specifies it | Role in the system |
| --- | --- | --- | --- |
| **AIM-PRO** metamodels (jjodel) | *What* is taught and *why*: competences, scenarios, learning tasks, assessment design, certification | The AIM-PRO consortium | **Input.** Read as exported, never edited |
| **ALM** (Agnostic Learning Metamodel) | The *concrete course* and its *state*: structure, content, resources, agents, rules, decisions, progress | The prototype team | **Single source of truth.** Records proposals, decisions and state changes |
| **Studio** | *How* a teacher builds the course | The prototype team, for teachers | **Where people decide.** Agents propose, the teacher decides |
| **LPMN** | *How a delivered course flows*: what opens after what, when an activity is passed, remediation, repetition | The partner (FBK) | **Output**, at first: a notation the course flow is compiled to, for validation and simulation |

In one line: AIM-PRO says *what and why*, ALM keeps the truth, the studio is
where a person decides, LPMN describes *how the course flows*.

The rule of ALM applies to every part: **agents propose, people decide, ALM
records** (ChangeProposal → HumanDecision → StateChange).

## 2. Interaction flow

```
 DESIGN                             AUTHORING (Studio)                       DELIVERY
 ──────                             ──────────────────                       ────────
 AIM-PRO export ──import──┐
 (competences, scenarios) │         ┌──────────────────────────────┐
                          ├────────▶│ ALM domain_configuration     │──release──▶ frozen version
 Teacher's syllabus ──────┤         │  structure, lessons          │                  │
 Teacher's material ──────┤         │  material + agent-use flag   │                  ▼
 Curator's suggestions ───┘         │  support agents switched on  │            Learner app
        ▲                           │  progression rules           │                  │
        │ proposals                 └───────────────┬──────────────┘                  ▼
   Agents (Curator, Evaluator,                      │ compile          LearningService (runtime)
   Teacher, Trainer, ...)                           ▼                     │        │
        ▲                                    LPMN (validation,            │        └─▶ support agents
        └─ the teacher decides each proposal  simulation, later           │            (only those switched on,
                                              shadow mode)                ▼             only allowed material)
                                                              ALM execution_state
                                                              attempts → applied evaluations
                                                              → learning state (derived)
                                                              → what is available now
```

1. **Design.** A course starts from one of two sources:
   - the AIM-PRO export, read by the Curator (S09a);
   - the teacher's own syllabus and material, plus the Curator's suggestions
     (milestone M4, D40–D42).

   In both cases ALM receives *proposals* that keep their provenance (source id
   and version).
2. **Authoring in the studio.** The teacher:
   - reviews and applies the structure;
   - decides, for each material, whether the agents may use it (D41);
   - switches on the support agents of the course (D42);
   - chooses progression rules in plain words, for example "lesson 3 opens
     when quiz 2 is passed".

   Everything is recorded in ALM.
3. **Release.** A version of the course is frozen with its resource bindings
   (S10).
4. **Delivery.** The learner acts in the learner app. The runtime plans only
   the agents switched on, with the allowed material only. Applied evaluations
   produce the learning state. From that state the flow computes what is
   available now; this computation does not exist yet and is S21.
5. **LPMN.** At first it controls nothing. The flow recorded in ALM is
   *compiled* to LPMN, for three uses:
   - the partner validates and simulates it;
   - in shadow mode the LPMN engine also computes what is available, and its
     answers are compared with ALM's;
   - only if the partner adopts the ALM profile and the answers agree, the LPMN
     engine may run the flow, connected through its gateway.

## 3. Who specifies what

| Who | Specifies | Where | Does **not** |
| --- | --- | --- | --- |
| AIM-PRO consortium | Competences, scenarios, assessment blueprints | jjodel, JSON export | Define the concrete course |
| Partner (FBK) | The LPMN notation and engine | aim-pro-eu/LPMN | Write learner state, or own the course |
| Prototype team | ALM, the studio, the runtime, the AIM-PRO import, the ALM → LPMN compiler | This repository | Edit AIM-PRO, or fork LPMN |
| Teacher | Structure, material and its agent-use flag, accepted suggestions, support agents, progression rules | Studio | Write prompts, YAML or LPMN |
| Agents | Proposals: suggestions, content, exercises, summaries, mind maps | Studio jobs, runtime | Decide or apply anything |
| Learner | Their actions: answers and attempts | Learner app | — |
| Owner | Decisions (D…) | `./aim` | — |

## 4. How the integration is engineered

### 4.1 One direction for every arrow

AIM-PRO flows into ALM; ALM flows out to LPMN. Nobody edits a course in LPMN and
brings it back. A new LPMN draft therefore changes only the compiler, never ALM,
the studio or the runtime.

### 4.2 A contract at every boundary

- **AIM-PRO input.** One adapter per export version. Every copied element keeps
  its source id and version (profile rule P1, accepted in principle by the
  partner).
- **LPMN output.** A compiler that produces LPMN conforming to the *ALM profile*
  (P1–P10 in the D43 notes). Its core rules:
  - LPMN never writes learner mastery;
  - no generated content is used without a human decision;
  - state is read from ALM only.
- **LPMN gateway.** The correspondence below is to be verified in I4:

  | LPMN work item | ALM / prototype |
  | --- | --- |
  | PERFORM | A learner activity in the learner app |
  | AGENT, GENERATE | A request to a support agent; the result is a proposal |
  | CHOOSE | A learner's choice |
  | SERVICE | A system action of the prototype |

### 4.3 The teacher sees patterns, never the notation

The studio offers a few flow patterns. They cover what a teacher usually asks:

- sequence;
- a lesson unlocked after a quiz is passed;
- remediation when a prerequisite is missing;
- repeat until success, at most N times;
- a choice between cases.

Each pattern becomes ALM rules (ProcessNode composition, completionRule,
Prerequisite kinds, three-valued RuleDefinition) and a matching LPMN block (if,
repeat, choice, onUnmet handlers).

### 4.4 Authority is separate from computation

The flow engine, ours or LPMN's, computes what is available. The learner state
is derived only from applied evaluations. Whatever is generated at run time is a
proposal.

### 4.5 A shared conformance suite

Synthetic courses (LPO-AI, SE-AI, biology, software engineering) with event
sequences and the expected availability at each step: what must be open and
what must not. The suite runs in the prototype's CI and is given to the partner.
Every new LPMN draft is measured against it.

### 4.6 Integration by reversible stages

| Stage | What | Step |
| --- | --- | --- |
| 1 | The ALM-native flow: availability computed by the runtime from the released course | S21 |
| 2 | Offline compilation of released synthetic courses to LPMN, profile checks, simulation | S22 |
| 3 | Shadow mode: the LPMN engine computes availability on the same events, answers compared, ALM decides | after S22 |
| 4 | The LPMN engine runs the flow through its gateway, with ALM as an adapter | only if the partner adopts the profile |

If the partner changes direction, the prototype stops at the stage reached and
loses nothing.

## 5. Open points

- D43: option C is proposed after the owner's confirmation in chat (29 Dec
  2026) and becomes the decision when the owner runs `./aim accept D43`.
- Log: for now the LPMN engine keeps its own log and events beside ALM's
  records. The duplication is accepted (owner, 29 Dec 2026); ALM remains the
  authority on what is true.
- The partner has answered only on P1 ("design uses the AIM-PRO metamodel; only
  what the process needs is copied into LPMN"). P2 (no mastery writes), P5 (no
  generation without a human decision) and P8 (single source of truth) are open
  (owner check C5).
- The gateway correspondence of §4.2 is unverified against a running LPMN
  engine.
