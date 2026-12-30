# An ALM profile of LPMN: a proposal for discussion

Draft for the LPMN team, 30 December 2026. From the AIM-PRO AI Literacy prototype (ALM).

**Based on:** LPMN draft 5 at `3343205` (27 Dec 2026, constitution v2.0.0): `docs/lpmn-metamodel.md`,
`docs/lpmn-runtime.md`, `docs/lpmn-expressions.md`, `docs/lpmn-api.md`, `docs/lpmn-adapters.md`,
`src/tools/check_v5.py`. ALM at `aim-pro-eu/AIM-PRO-AILiteracy` `main`.

## Why a profile

ALM and LPMN cover different ground. ALM holds what a course is and what is true about its learners: the released
design, enrolment, evidence, evaluations decided by a person, and the learning state. LPMN describes how a course
runs: blocks, prerequisites, remediation, timeouts, work for people and agents. Nothing in ALM today computes what a
learner can do next, and LPMN does that well.

We would like the two to work together without either redesigning the other. The proposal is an **ALM profile of
LPMN**: a subset of LPMN draft 5 plus ten rules that an LPMN model must follow when it runs a course whose content and
learners live in ALM. In one line:

> **LPMN decides what can happen next; ALM decides what is true.**

The profile changes nothing for LPMN models that are not run with ALM. It needs at most two small additions to the
language (section 4). It needs no change to the ALM contract.

## 1. The rules

### P1. Copy only what the process needs, and keep the trace

An LPMN model run with ALM is **derived** from a course released in ALM. It is not written again by hand.

- Every competence, goal, strategy, resource and prerequisite the model contains names the ALM or AIM-PRO entity it
  comes from, with that entity's version.
- The model adds no domain concept that the released design does not have. For example, it does not split one
  AIM-PRO competency into two new competences.
- It copies everything that decides execution: the kind of each prerequisite (P4) and the evidence an assessment
  accepts.

This agrees with what you told us on 23 December: design uses the AIM-PRO metamodel, and the process definition
copies into LPMN only what it needs. P1 adds the trace back to the source, so that a copy can be checked against the
release it came from.

*In LPMN today:* `Element` has `name`, `title` and `description`, and no field for a source. See addition A1.

### P2. Achievement is read, never written

In ALM, a change to what a learner has acquired comes from an evaluation, a rule and a person's decision.

- In a profile model, no effect writes `member.mastery[...]`.
- The ALM adapter completes an assessment's work item (`work.complete`) only after a person has applied the
  evaluation in ALM. ALM's result can be returned as an output of the work item.
- Conditions read that output. They do not compute achievement from scores inside the model.

*In LPMN today:* effects may write mastery from scores (as in the Rennes SCN01 and SCN02 models). Under the profile,
`check_v5.py` would flag such effects.

### P3. Unknown is not false

ALM's logic has three values: an unknown result is not a failure.

- Every output that comes from ALM has a type `T | null`. `null` means that ALM does not know yet.
- Every condition that reads such an output handles `null` explicitly, usually with a diagnostic path. It does not
  rely on the rule that a `null` condition counts as `false`.

*In LPMN today:* `null` already exists, and `== null` and `!= null` are allowed (`lpmn-expressions.md` §6). The rule
needs no language change, only a profile check.

### P4. Prerequisite kinds are kept

ALM prerequisites have a kind. `MANDATORY` blocks the activity. `RECOMMENDED` advises the learner and then lets the
activity start anyway.

*In LPMN today:* `MANDATORY` maps directly to `requires` with an `onUnmet` handler. For `RECOMMENDED`, we believe
draft 5 can already say "advise, then start" with this pattern:

```yaml
requires:
  - if: <condition>
onUnmet:
  do: <advice activity>
  jumpTo: <this activity>
  maxAttempts: 1
  exhausted: PROCEED
```

The first time the prerequisite is unmet, the handler runs the advice and jumps back to the activity. The check fails
again, the handler is exhausted, and `PROCEED` starts the instance (`lpmn-runtime.md` §3.4.1 and the table of
`exhausted` values). Without `jumpTo`, the flow would continue *after* the activity and skip it, which is not what
`RECOMMENDED` means. **Question Q1:** is this pattern correct, and would you rather name it (see A2)?

### P5. No generation at run time in profile v1

In ALM, every change to a course's design is a proposal that a person decides.

- Profile v1 contains no `adaptive` activity.
- A later version could allow generation, but only inside an envelope a person approved in ALM, with each generated
  fragment recorded in ALM as a proposal.

### P6. Agents are ALM's

- A work item of kind `AGENT` in a profile model is served by ALM's request cycle, with ALM's agent roles and their
  output contracts (for example the Socratic coach or the Trainer).
- An agent never completes an assessment. An agent's assessment can be evidence (`AGENT_ASSESSMENT`), but the
  completion follows P2.

*In LPMN today:* agents are `AgentProfile`s named by the activity, and the routing table can send all `AGENT` work to
one service (`lpmn-api.md`, routes). ALM would be that service.

### P7. No clash between roles

In LPMN, `TRAINER` is a human role. In ALM, the Trainer is an agent.

- A profile model does not use `TRAINER` for a person.
- Its human roles are model-defined roles named after ALM's human roles: `LEARNER`, `ASSESSOR`,
  `CONTENT_RESPONSIBLE`.

### P8. One source of truth

- ALM owns people, enrolment, content, evidence, evaluations and learning state.
- The engine keeps only its own marking: where each instance is in the flow. It keys this marking by opaque subject
  keys and content URIs, never by personal data.
- That marking can be rebuilt from ALM's facts.

### P9. Integration only through the gateway

ALM talks to the engine only through the gateway's existing commands and events:

| In ALM | Gateway |
| --- | --- |
| a course release is activated | `course.start` |
| a learner joins the course | `course.enrol` and `person.link` |
| work becomes available | `work.opened` → shown in the learner app |
| a learner hands in an attempt | `work.contribute` |
| a person applies an evaluation | `work.complete` |
| a work item of kind `AGENT` | an ALM request |

The trainer console stays a development tool. Teachers and learners use the ALM studio and learner app.

### P10. A frozen, versioned profile

- Each ALM release pins one LPMN tag and one profile version.
- Since constitution v2.0.0, `lpmn-api.md` is no longer normative, so the gateway can change without an amendment
  to the specification. The profile therefore also names the gateway version it relies on (Q4).

## 2. What profile v1 contains

| In profile v1 | Not in profile v1 |
| --- | --- |
| `sequence`, `if`, `repeat … until` | `adaptive` (P5) |
| `choice` made by a learner | `forEach` over groups (until ALM records groups) |
| `requires` with `onUnmet` (P4) | `invokes` |
| activities with performers, optionally assisted by ALM agents | physical resources |
| `duration`, `timeout`, `wait` | |
| `forEach` over people | |

## 3. Checks

The rules can be checked mechanically. We propose a `--profile alm` option in `check_v5.py`, or a separate checker,
that refuses or warns on:

- an element with no source (P1);
- an effect that writes `mastery` (P2);
- a condition that reads an ALM output without handling `null` (P3);
- a prerequisite with no kind, or a `RECOMMENDED` one that does not follow the pattern of P4;
- any construct outside the table of section 2;
- a person in the `TRAINER` role (P7).

## 4. Two small additions to the language

- **A1. A source on elements.** An optional `source` field on `Element`: the URI and version of the ALM or AIM-PRO
  entity the element was copied from (P1). It is optional, so models that are not run with ALM are unaffected.
- **A2. (Optional) A prerequisite kind.** `Prerequisite.kind: MANDATORY | RECOMMENDED`, defaulting to `MANDATORY`.
  This is needed only if you would rather name the kind than rely on the pattern of P4.

## 5. A joint plan

| Stage | What | Touches ALM's runtime |
| --- | --- | --- |
| 0 | Agree the profile and record it in the LPMN specification | no |
| 1 | The profile checks in `check_v5.py` (section 3) | no |
| 2 | Offline export of released synthetic ALM courses to LPMN, then validation and simulation (the local engine of feature 004 fits well) | no |
| 3 | Shadow mode: ALM sends its facts to the gateway, read-only, and compares what the engine says is available with what happened | no |
| 4 | Availability shown in the ALM learner app, behind a switch per course | yes |

Stages 0 to 3 change nothing in how ALM runs a course. Stage 4 starts only if stages 2 and 3 work.

## 6. What we ask you

For each rule P1–P10 and each addition A1–A2: **agree**, **agree with a change** (which one), or **disagree** (why).

And these questions:

- **Q1.** Is the P4 pattern (`jumpTo` the activity itself, `maxAttempts: 1`, `exhausted: PROCEED`) the right way to
  say "advise, then start" in draft 5?
- **Q2.** Should the profile live in the LPMN specification, or in a separate document that LPMN references?
- **Q3.** Is `null` as "not known yet" (P3) compatible with the Coloured Petri Net semantics of guards, given that a
  guard needs `== null` or `!= null` to be explicit?
- **Q4.** Which gateway version would you commit to for a profile v1, now that `lpmn-api.md` is no longer normative?
- **Q5.** Is the client of feature 004 (`specs/004-simple-client/`) the interface you would like an ALM adapter to
  use in stage 3?

Your answer can go in an issue on `aim-pro-eu/LPMN` or `aim-pro-eu/AIM-PRO-AILiteracy`, or in a reply to this note.
