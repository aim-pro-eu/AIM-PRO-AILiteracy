"""The help a learner may ask from each activity page (D45, S13c): the Socratic coach, the Teacher, both or none.

The teacher chooses it per activity, from the course's list of activities, as
part of the course design. It lives in ALM 1.0 with no new field: one
``RuleDefinition`` per learning design (a declarative decision criterion,
reviewed with the design), with the identifier ``learner-help:<design id>``.

- ``purpose``: :data:`HELP_PURPOSE`, fixed;
- ``inputs``: the ids of the design's activities the teacher chose for, in order;
- ``condition``: the choice itself, canonical JSON (keys sorted) from activity id to the helps
  on there (ALM ``WorkerRole`` values ``SOCRATIC`` and ``TEACHER``);
- ``outcome``, ``unknownBehavior``, ``approvalRequirement``: fixed texts.

The authoring project names the rule (``ProjectManifest.learner_help``), so the
project's ``DomainModel`` lists it and a release freezes it with the rest of the
design (the release closure follows the domain); a delivery reads it from the
active domain of its imported release. Without a rule, or for an activity the
rule does not name (one added later), the defaults apply: both helps on every
activity except an assessed one (``ASSESS``), where none is on.

The runtime checks the helps before planning: a question for a help that is off
gets :data:`HELP_OFF` and no model call.
"""

from __future__ import annotations

import json
from typing import Iterable, Literal

from learning.contracts import Entity, EntityRef
from learning.store import canonical


Help = Literal['SOCRATIC', 'TEACHER']
HELPS: tuple[Help, ...] = ('SOCRATIC', 'TEACHER')
# The request intent of each help (learning.planning.ROLE_CONTRACTS).
HELP_OF_INTENT = {'SOCRATIC_GUIDANCE': 'SOCRATIC', 'EXPLAIN': 'TEACHER'}
HELP_PREFIX = 'learner-help:'
HELP_PURPOSE = ('Decide which help a learner may ask from each activity page: the Socratic coach (SOCRATIC), '
                'the Teacher (TEACHER), both or none (D45).')
HELP_FIELDS = {
    'purpose': HELP_PURPOSE,
    'outcome': 'A help listed for the activity is offered on its page and planned; any other help is refused '
               'before planning, with no model call.',
    'unknownBehavior': 'An activity the condition does not name gets the defaults: both helps, none on an ASSESS '
                       'activity.',
    'approvalRequirement': "The course's content responsible reviews and applies it with the course design."}
HELP_OFF = 'Your teacher has not turned on this help for this activity.'


def default_helps(intent: str) -> tuple[Help, ...]:
    """D45's defaults, which the teacher can change: none on an assessed activity, both elsewhere."""
    return () if intent == 'ASSESS' else HELPS


def help_rule_id(design_id: str) -> str:
    return HELP_PREFIX + design_id


def design_activities(get, design_ref) -> tuple[tuple[Entity, Entity], ...]:
    """The design's activities in course order, each with its unit: ``(unit, activity)``, each activity once."""
    design = get(design_ref)
    found, seen = [], set()

    def visit(node_ref):
        node = get(node_ref)
        for ref in node.fields['activities']:
            activity = get(ref)
            if activity.id not in seen:
                seen.add(activity.id)
                found.append((node, activity))
        for child in node.fields['children']:
            visit(child)

    visit(design.fields['root'])
    return tuple(found)


def help_fields(choices: dict[str, Iterable[str]]) -> dict:
    """The fields of the help rule for ``choices``: activity id → the helps on there, in the course's order."""
    condition = {activity: [h for h in HELPS if h in set(helps)] for activity, helps in choices.items()}
    return {**HELP_FIELDS, 'inputs': list(condition), 'condition': canonical(condition)}


def read_condition(rule: Entity) -> dict[str, tuple[Help, ...]]:
    """The choice a help rule records; ``ValueError`` when it is not one this module wrote."""
    fields = rule.fields
    if rule.type != 'RuleDefinition' or not rule.id.startswith(HELP_PREFIX) or fields.get('purpose') != HELP_PURPOSE:
        raise ValueError('Not a learner help rule')
    try:
        condition = json.loads(fields['condition'])
    except (TypeError, ValueError):
        raise ValueError('The learner help rule has no readable condition') from None
    inputs = list(fields.get('inputs', ()))
    if (not isinstance(condition, dict) or len(set(inputs)) != len(inputs) or set(condition) != set(inputs) or
            any(not isinstance(v, list) or len(set(v)) != len(v) or not set(v) <= set(HELPS)
                for v in condition.values())):
        raise ValueError('The learner help rule has no readable condition')
    chosen = {activity: tuple(condition[activity]) for activity in inputs}
    expected = help_fields(chosen)
    if expected != {key: fields.get(key) for key in expected}:
        raise ValueError('The learner help rule differs from its fixed texts')
    return chosen


def help_rule(snapshot) -> Entity | None:
    """The help rule of the context's learning design in its active domain, or ``None``."""
    design = snapshot.context.fields.get('learningDesign')
    if not design:
        return None
    wanted = help_rule_id(EntityRef.model_validate(design).id)
    found = [e for e in snapshot.active_domain() if e.type == 'RuleDefinition' and e.id == wanted]
    return found[0] if len(found) == 1 else None


def helps_of(activity: Entity, rule: Entity | None) -> tuple[Help, ...]:
    """The helps a learner may ask from ``activity`` under the help ``rule``: the teacher's choice, else the defaults."""
    chosen = read_condition(rule) if rule is not None else {}
    return chosen.get(activity.id, default_helps(activity.fields['intent']))


def allowed_helps(snapshot, activity: Entity) -> tuple[Help, ...]:
    """The helps a learner may ask from ``activity`` in the context of ``snapshot``."""
    return helps_of(activity, help_rule(snapshot))


def refused_help(snapshot, request) -> EntityRef | None:
    """The requested activity whose page does not offer the help the request asks, or ``None``.

    Only a question to the coach or the Teacher in a LEARNING context is checked.
    """
    wanted = HELP_OF_INTENT.get(request.intent)
    if wanted is None or snapshot.context.fields['mode'] != 'LEARNING':
        return None
    rule = help_rule(snapshot)
    for ref in (*request.activity_refs, *(r for r in request.references if r.type == 'ActivityDefinition')):
        activity = snapshot.get(ref)
        if activity.type == 'ActivityDefinition' and wanted not in helps_of(activity, rule):
            return activity.ref
    return None
