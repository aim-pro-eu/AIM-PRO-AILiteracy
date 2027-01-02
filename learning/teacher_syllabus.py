"""The teacher's own course structure (S16, D40 option A): phases and lessons in the teacher's words.

A *teacher syllabus* is a syllabus kind beside the Curator's ``aimpro-syllabus`` and independent of it: no AIM-PRO
export, learning target, practice, competency or corpus citation. It holds the course title and audience, the
phases in order and, for each lesson, a stable key, a title, a purpose, the planned activities (EXPLAIN, PRACTICE,
ASSESS) and the learning outcomes as the teacher wrote them.

It is written in the studio, or read from the plain outline layout of ``examples/teacher-led/`` without a model
(:func:`parse_outline`). Either way it becomes a proposal the teacher reviews, decides and applies through the
generic ALM lifecycle; the teacher may decide and apply their own proposal (D40). It maps onto unchanged ALM
entities: a Topic for the course and one per lesson (the purpose is its definition), a LearningOutcome per outcome,
a UNIT ProcessNode per lesson inside a PHASE per phase, a root PHASE, the LearningDesign and a DomainModel.

A revision is compared with the applied structure lesson by lesson, lessons paired by their key
(:func:`compare`), as the Curator's syllabus pairs units by target (D27).
"""

from __future__ import annotations

import json
import re
from typing import Literal
from uuid import uuid4

from pydantic import Field

from learning.contracts import Entity, EntityRef, Provenance, Record, Text, entity_data, make_entity
from learning.metamodel import validate_entity
from learning.store import canonical


FORMAT = 'teacher-syllabus'
LINK_FORMAT = 'teacher-syllabus-link'
# The same limit as the Curator's syllabus (S09a): the project generators take as many units.
LESSONS = 96
Intent = Literal['EXPLAIN', 'PRACTICE', 'ASSESS']
INTENTS: tuple[Intent, ...] = ('EXPLAIN', 'PRACTICE', 'ASSESS')
# The content kind that provides each planned activity, as the project generators do (S09c).
INTENT_KINDS = {'ASSESS': 'ASSESSMENT', 'EXPLAIN': 'TEACHER_CONTENT', 'PRACTICE': 'TRAINER_CONTENT'}
KEY = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}')


class TeacherSyllabusError(ValueError):
    """A fixed text: the structure does not pass a check, or the outline cannot be read. Never course content."""


class TeacherLesson(Record):
    key: Text
    title: Text
    purpose: Text
    planned_intents: tuple[Intent, ...] = Field(min_length=1)
    outcomes: tuple[Text, ...] = Field(min_length=1)


class TeacherPhase(Record):
    title: Text
    lessons: tuple[TeacherLesson, ...] = Field(min_length=1)


class TeacherSyllabusDraft(Record):
    """The whole structure of a course, as its teacher writes it."""
    kind: Literal['TEACHER_SYLLABUS'] = 'TEACHER_SYLLABUS'
    title: Text
    audience: Text | None = None
    language: Text | None = None
    description: Text | None = None
    phases: tuple[TeacherPhase, ...] = Field(min_length=1)

    def lessons(self) -> tuple[TeacherLesson, ...]:
        return tuple(lesson for phase in self.phases for lesson in phase.lessons)


def checked(draft) -> TeacherSyllabusDraft:
    """The draft, if it passes the deterministic checks; :class:`TeacherSyllabusError` otherwise."""
    draft = TeacherSyllabusDraft.model_validate(draft.model_dump(mode='json') if hasattr(draft, 'model_dump')
                                                else draft)
    lessons = draft.lessons()
    if len(lessons) > LESSONS:
        raise TeacherSyllabusError(f'A course has at most {LESSONS} lessons')
    if len({lesson.key for lesson in lessons}) != len(lessons):
        raise TeacherSyllabusError('Lesson keys must be unique')
    for lesson in lessons:
        if not KEY.fullmatch(lesson.key):
            raise TeacherSyllabusError('A lesson key has letters, digits, dots, dashes or underscores only')
        if len(set(lesson.planned_intents)) != len(lesson.planned_intents):
            raise TeacherSyllabusError('A lesson lists an activity twice')
        if len(set(lesson.outcomes)) != len(lesson.outcomes):
            raise TeacherSyllabusError('A lesson lists an outcome twice')
    return draft


def required_kinds(draft: TeacherSyllabusDraft) -> tuple[str, ...]:
    """What a teacher-led project needs before release (owner, 2 January 2027): the structure, and the content
    kind of every activity its lessons plan."""
    planned = {intent for lesson in draft.lessons() for intent in lesson.planned_intents}
    return ('SYLLABUS', *(INTENT_KINDS[i] for i in ('ASSESS', 'EXPLAIN', 'PRACTICE') if i in planned))


# The outline (examples/teacher-led/README.md), read without a model.

ACTIVITIES = {'explanation': 'EXPLAIN', 'practice': 'PRACTICE', 'assessment': 'ASSESS'}
_PHASE = re.compile(r'## Phase \d+:\s*(.+)')
_LESSON = re.compile(r'### Lesson (\d+):\s*(.+)')
_FIELD = re.compile(r'(Audience|Language|Purpose|Activities):\s*(.*)')


def parse_outline(text: str) -> TeacherSyllabusDraft:
    """The structure written in the plain outline layout; :class:`TeacherSyllabusError` names the line it stops at.

    Lesson ``n`` gets the key ``lesson-n``. The result passes :func:`checked`.
    """
    title, header, description, phases = None, {}, [], []
    lesson, in_outcomes = None, False

    def fail(number, message):
        raise TeacherSyllabusError(f'Line {number}: {message}')

    def close(number):
        if lesson is None:
            return
        missing = [name for name in ('purpose', 'planned_intents', 'outcomes') if not lesson.get(name)]
        if missing:
            fail(number, 'a lesson needs a purpose, its activities and at least one outcome')
        phases[-1]['lessons'].append(lesson)

    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith('### '):
            match = _LESSON.fullmatch(line)
            if match is None:
                fail(number, 'a lesson heading reads "### Lesson <n>: <title>"')
            if not phases:
                fail(number, 'a lesson belongs to a phase')
            close(number)
            lesson, in_outcomes = {'key': 'lesson-' + match.group(1), 'title': match.group(2)}, False
        elif line.startswith('## '):
            match = _PHASE.fullmatch(line)
            if match is None:
                fail(number, 'a phase heading reads "## Phase <n>: <title>"')
            if title is None:
                fail(number, 'the outline starts with "# <course title>"')
            close(number)
            if phases and not phases[-1]['lessons']:
                fail(number, 'a phase needs at least one lesson')
            phases.append({'title': match.group(1), 'lessons': []})
            lesson, in_outcomes = None, False
        elif line.startswith('# '):
            if title is not None:
                fail(number, 'an outline has one course title')
            title = line[2:].strip()
        elif title is None:
            fail(number, 'the outline starts with "# <course title>"')
        elif lesson is None:
            if phases:
                fail(number, 'text between a phase heading and its first lesson is not read')
            match = _FIELD.fullmatch(line)
            if match and match.group(1) in ('Audience', 'Language'):
                header[match.group(1).lower()] = match.group(2).strip()
            else:
                description.append(line)
        elif line == 'Outcomes:':
            in_outcomes = True
            lesson.setdefault('outcomes', [])
        elif in_outcomes and line.startswith('- '):
            lesson['outcomes'].append(line[2:].strip())
        else:
            match = _FIELD.fullmatch(line)
            if match is None or match.group(1) not in ('Purpose', 'Activities'):
                fail(number, 'a lesson has "Purpose:", "Activities:" and "Outcomes:" with one outcome per "- " line')
            in_outcomes = False
            if match.group(1) == 'Purpose':
                lesson['purpose'] = match.group(2).strip()
            else:
                names = [name.strip().lower() for name in match.group(2).split(',') if name.strip()]
                if not names or any(name not in ACTIVITIES for name in names):
                    fail(number, 'activities are explanation, practice or assessment, comma separated')
                lesson['planned_intents'] = [ACTIVITIES[name] for name in names]
    last = len(text.splitlines()) or 1
    if title is None:
        fail(last, 'the outline starts with "# <course title>"')
    close(last)
    if not phases or not phases[-1]['lessons']:
        fail(last, 'a course needs a phase with at least one lesson')
    try:
        draft = TeacherSyllabusDraft.model_validate({
            'title': title, **header, 'description': ' '.join(description) or None, 'phases': phases})
    except ValueError:
        raise TeacherSyllabusError('The outline has an empty title, purpose or outcome') from None
    return checked(draft)


# The ALM records of a proposal.

class LessonLink(Record):
    key: Text
    node: EntityRef


class TeacherSyllabusArtifact(Record):
    format: Literal['teacher-syllabus'] = FORMAT
    format_version: Literal[1] = 1
    context_id: Text
    outline: EntityRef
    lessons: tuple[LessonLink, ...] = Field(min_length=1)
    draft: TeacherSyllabusDraft
    written_by: Text
    # The proposal this one revises (a pending proposal or the applied one), omitted for a first structure.
    revises: EntityRef | None = Field(None, exclude_if=lambda value: value is None)


def artifact_of(entity: Entity) -> TeacherSyllabusArtifact | None:
    """The teacher syllabus payload of a Resource, or ``None`` when it holds none."""
    if entity.type != 'Resource':
        return None
    try:
        raw = json.loads(entity.fields.get('contentOrLocator', ''))
    except (TypeError, ValueError):
        return None
    if not isinstance(raw, dict) or raw.get('format') != FORMAT:
        return None
    return TeacherSyllabusArtifact.model_validate(raw)


def linked_syllabus(design: Entity) -> EntityRef | None:
    """The syllabus Resource a LearningDesign was made from, when it is a teacher syllabus outline."""
    found = []
    for raw in design.provenance.sources:
        try:
            link = json.loads(raw)
        except ValueError:
            continue
        if isinstance(link, dict) and link.get('format') == LINK_FORMAT:
            found.append(EntityRef.model_validate(link['syllabus']))
    return found[0] if len(found) == 1 else None


def candidates(draft, context, *, revises: EntityRef | None = None) -> tuple[Entity, ...]:
    """The ALM records of the teacher's structure, ending with the updated course root."""
    draft = checked(draft)
    root = context.snapshot.context
    if (root.fields['mode'], root.fields['status']) != ('PREPARATION', 'DRAFT'):
        raise TeacherSyllabusError('A course structure needs a course in preparation')
    subject = context.request.subject_key
    prefix = 'teacher-syllabus-' + uuid4().hex
    result = []

    def make(kind, key, fields):
        value = make_entity(kind, prefix + ':' + key, fields, origin='GENERATED_PROPOSAL', responsible=subject)
        value = value.model_copy(update={'provenance': Provenance(
            origin='GENERATED_PROPOSAL', responsible=subject,
            rationale="The teacher's own course structure; no agent wrote or reviewed it.")})
        value = validate_entity(entity_data(value), context.contract)
        result.append(value)
        return value

    def ref(value):
        return value.ref.model_dump()

    course = make('Topic', 'topic:course', {
        'name': draft.title, 'definition': draft.description or draft.audience or draft.title})
    topics, outcomes, units, phases = [course], [], [], []
    for p, phase in enumerate(draft.phases):
        children, phase_outcomes = [], []
        for lesson in phase.lessons:
            topic = make('Topic', 'topic:' + lesson.key, {'name': lesson.title, 'definition': lesson.purpose})
            topics.append(topic)
            own = [make('LearningOutcome', f'outcome:{lesson.key}:{i}', {
                'statement': statement, 'topics': [ref(topic)]}) for i, statement in enumerate(lesson.outcomes)]
            outcomes.extend(own)
            phase_outcomes.extend(own)
            unit = make('ProcessNode', 'unit:' + lesson.key, {
                'name': lesson.title, 'kind': 'UNIT', 'outcomes': [ref(o) for o in own]})
            units.append(unit)
            children.append(unit)
        phases.append(make('ProcessNode', f'phase:{p}', {
            'name': phase.title, 'kind': 'PHASE', 'composition': 'SEQUENTIAL',
            'children': [ref(c) for c in children], 'outcomes': [ref(o) for o in phase_outcomes]}))
    course_node = make('ProcessNode', 'course', {
        'name': draft.title, 'kind': 'PHASE', 'composition': 'SEQUENTIAL',
        'children': [ref(p) for p in phases], 'outcomes': [ref(o) for o in outcomes]})
    design = make('LearningDesign', 'design', {
        'name': draft.title, 'root': ref(course_node), 'outcomes': [ref(o) for o in outcomes], 'strategies': []})
    artifact = TeacherSyllabusArtifact(
        context_id=root.id, outline=design.ref, draft=draft, written_by=subject, revises=revises,
        lessons=tuple(LessonLink(key=lesson.key, node=unit.ref) for lesson, unit in zip(draft.lessons(), units)))
    syllabus = make('Resource', 'syllabus', {
        'title': 'Teacher syllabus: ' + draft.title, 'contentOrLocator': canonical(artifact.model_dump(mode='json')),
        'topics': [ref(t) for t in topics], 'outcomes': [ref(o) for o in outcomes],
        'usageConditions': "The teacher's course structure; approval does not authorize teaching resource use."})
    link = canonical({'format': LINK_FORMAT, 'format_version': 1, 'syllabus': ref(syllabus)})
    linked = design.model_copy(update={'provenance': design.provenance.model_copy(update={'sources': [link]})})
    result[result.index(design)] = linked
    domain = make('DomainModel', 'model', {
        'name': draft.title, 'scope': "The teacher's course structure, without activities; approval and "
                                      'application remain explicit.',
        'topics': [ref(t) for t in topics], 'outcomes': [ref(o) for o in outcomes],
        'definitions': [ref(e) for e in result if e.type not in {'Topic', 'LearningOutcome'}]})
    updated = root.model_copy(update={'version': uuid4().hex, 'provenance': domain.provenance, 'fields': {
        **root.fields, 'models': [*root.fields['models'], ref(domain)], 'learningDesign': ref(linked)}})
    result.append(validate_entity(entity_data(updated), context.contract))
    return tuple(result)


# Comparison, lesson by lesson.

LESSON_FIELDS = ('title', 'purpose', 'planned_intents', 'outcomes', 'phase')
LessonField = Literal['title', 'purpose', 'planned_intents', 'outcomes', 'phase']


class LessonComparison(Record):
    status: Literal['ADDED', 'REMOVED', 'CHANGED', 'UNCHANGED']
    key: Text
    # The phase the lesson is in: after the change, or before for a removed lesson.
    phase: Text
    # The phase it was in before, for a lesson in both structures.
    previous_phase: Text | None = None
    before: TeacherLesson | None
    after: TeacherLesson | None
    changed_fields: tuple[LessonField, ...] = ()


class TeacherSyllabusComparison(Record):
    """``lessons`` follows the later structure; a removed lesson follows the lesson before it in the earlier one."""
    title_changed: bool
    audience_changed: bool
    phases_added: tuple[Text, ...]
    phases_removed: tuple[Text, ...]
    # The paired lessons are in another relative order.
    order_changed: bool
    lessons: tuple[LessonComparison, ...] = Field(min_length=1)


def _placed(draft):
    return [(phase.title, lesson) for phase in draft.phases for lesson in phase.lessons] if draft else []


def compare(before: TeacherSyllabusDraft | None, after: TeacherSyllabusDraft) -> TeacherSyllabusComparison:
    """``after`` against ``before``, lessons paired by key; with no ``before`` every lesson is added.

    A lesson moved to another phase is ``CHANGED`` with ``phase`` among its changed fields.
    """
    earlier = _placed(before)
    index = {lesson.key: (i, phase, lesson) for i, (phase, lesson) in enumerate(earlier)}
    rows, paired = [], []
    for phase, lesson in _placed(after):
        old = index.get(lesson.key)
        if old is None:
            rows.append(LessonComparison(status='ADDED', key=lesson.key, phase=phase, before=None, after=lesson))
            continue
        position, old_phase, old_lesson = old
        paired.append(position)
        changed = tuple(name for name in LESSON_FIELDS if (old_phase != phase if name == 'phase' else
                                                            getattr(old_lesson, name) != getattr(lesson, name)))
        rows.append(LessonComparison(status='CHANGED' if changed else 'UNCHANGED', key=lesson.key, phase=phase,
                                     previous_phase=old_phase, before=old_lesson, after=lesson, changed_fields=changed))
    kept = {lesson.key for _, lesson in _placed(after)}
    for i, (phase, lesson) in enumerate(earlier):
        if lesson.key in kept:
            continue
        previous = next((earlier[j][1].key for j in range(i - 1, -1, -1) if earlier[j][1].key in kept), None)
        at = 0 if previous is None else next(n for n, row in enumerate(rows) if row.key == previous) + 1
        while at < len(rows) and rows[at].status == 'REMOVED':
            at += 1
        rows.insert(at, LessonComparison(status='REMOVED', key=lesson.key, phase=phase, before=lesson, after=None))
    before_phases = [p.title for p in before.phases] if before else []
    after_phases = [p.title for p in after.phases]
    return TeacherSyllabusComparison(
        title_changed=before is not None and before.title != after.title,
        audience_changed=before is not None and before.audience != after.audience,
        phases_added=tuple(p for p in after_phases if p not in before_phases),
        phases_removed=tuple(p for p in before_phases if p not in after_phases),
        order_changed=paired != sorted(paired), lessons=tuple(rows))


# The teacher's proposals in a course: recorded, read back and resolved once applied.

class NoTeacherSyllabus(ValueError):
    """The course has no proposal under this id, or the proposal holds no teacher syllabus."""


class ProposedTeacherSyllabus(Record):
    """A teacher syllabus proposal, whatever its status, with its syllabus Resource and payload."""
    proposal: Entity
    syllabus: Entity
    artifact: TeacherSyllabusArtifact


def proposed(store, context, proposal_id) -> ProposedTeacherSyllabus:
    """The teacher syllabus of the course's proposal ``proposal_id``; :class:`NoTeacherSyllabus` otherwise."""
    from learning.decisions import proposal_candidates
    root = context.snapshot.context
    proposal = next((p for p in store.owned(root.id, 'ChangeProposal') if p.id == proposal_id), None)
    if proposal is None:
        raise NoTeacherSyllabus('Unknown syllabus proposal')
    found = [(c, a) for c in proposal_candidates(store, proposal) if (a := artifact_of(c)) is not None]
    if len(found) != 1:
        raise NoTeacherSyllabus('The proposal holds no teacher syllabus')
    syllabus, artifact = found[0]
    if artifact.context_id != root.id:
        raise ValueError('Syllabus payload belongs to another course')
    return ProposedTeacherSyllabus(proposal=proposal, syllabus=syllabus, artifact=artifact)


def applied(store, context) -> ProposedTeacherSyllabus | None:
    """The proposal that applied the course's current design, when that design is a teacher syllabus outline."""
    root = context.snapshot.context
    design_ref = root.fields.get('learningDesign')
    if design_ref is None:
        return None
    link = linked_syllabus(context.snapshot.get(EntityRef.model_validate(design_ref)))
    if link is None:
        return None
    for proposal in store.owned(root.id, 'ChangeProposal'):
        if proposal.fields['status'] == 'APPLIED' and link.model_dump() in proposal.fields['candidateDefinitions']:
            found = proposed(store, context, proposal.id)
            if found.syllabus.ref == link and found.artifact.outline.model_dump() == design_ref:
                return found
    return None


def design_kind(store, context) -> Literal['NONE', 'TEACHER_SYLLABUS', 'OTHER']:
    """What the course's current design is: none yet, a teacher syllabus outline, or another design."""
    if context.snapshot.context.fields.get('learningDesign') is None:
        return 'NONE'
    return 'TEACHER_SYLLABUS' if applied(store, context) is not None else 'OTHER'


def propose_syllabus(service, context_id, subject_key, *, request_id, draft, revises=None):
    """Record the teacher's structure as a proposal by that teacher; no model. Replayed by ``request_id``.

    ``revises`` is the id of the teacher syllabus proposal this one replaces (pending or applied), or ``None``.
    The checks, the proposal and the request's result share one write transaction.
    """
    from learning.context import LearningRequest
    from learning.decisions import create_proposal, save_proposal
    from learning.outputs import LearningResponse
    from learning.projects import _authorize, _draft
    draft = checked(draft)
    payload = canonical({'operation': 'TEACHER_SYLLABUS_PROPOSE', 'subject_key': subject_key,
                         'revises': revises, 'draft': draft.model_dump(mode='json')})
    with service.store.write_transaction():
        context = service._context(context_id, subject_key)
        LearningRequest(request_id=request_id, context_ref=context.snapshot.context.ref, subject_key=subject_key,
                        text='Propose the course structure', intent='CURATE')
        cached = service.store.request_result(request_id, context_id, payload)
        if cached is not None:
            return LearningResponse.model_validate(cached)
        _authorize(context)
        _draft(context)
        base = None if revises is None else proposed(service.store, context, revises).proposal.ref
        service.store.reserve_request(request_id, context_id, payload)
        root = context.snapshot.context
        saved = candidates(draft, context, revises=base)
        proposal = create_proposal(context, (root.ref,), saved, (
            "Review the teacher's course structure: phases, lessons, their purpose, planned activities and "
            'outcomes, written by the teacher and not reviewed by an agent; no approval or learner progress is '
            'inferred.'))
        save_proposal(service.store, context, proposal, saved)
        result = LearningResponse(kind='PROPOSAL', content='The course structure awaits the teacher\'s decision.',
                                  proposal_refs=(proposal.ref,), application_status='pending')
        service.store.finish_request(request_id, context_id, result.model_dump(mode='json'))
        return result


def proposal_view(store, context, proposal_id):
    """``(found, refined, current, design)``: the proposal, the one it revises, the applied structure and what the
    course's design is, for the teacher to compare."""
    found = proposed(store, context, proposal_id)
    revises = found.artifact.revises
    refined = None if revises is None else proposed(store, context, revises.id)
    current = applied(store, context)
    return found, refined, current, design_kind(store, context)


def resolve_artifact(store, context, syllabus_ref):
    """The applied teacher syllabus ``syllabus_ref`` with the proof of its approval and application.

    Returns ``(artifact, receipt, saved)``: the payload, the :class:`~learning.authoring.ReviewReceipt` and the
    candidates of the proposal that applied it. ``ValueError`` when it is not one exact applied teacher syllabus.
    """
    from learning.authoring import review_receipt
    from learning.decisions import proposal_candidates
    root = context.snapshot.context
    syllabus = store.read(EntityRef.model_validate(syllabus_ref), owner=root.id)
    artifact = artifact_of(syllabus)
    if artifact is None or artifact.context_id != root.id:
        raise ValueError('A teacher syllabus of this course is required')
    receipt = review_receipt(store, context, syllabus)
    saved = proposal_candidates(store, store.read(receipt.proposal, owner=root.id))
    by_ref = {c.ref: c for c in saved}
    design = by_ref.get(artifact.outline)
    nodes = [by_ref.get(link.node) for link in artifact.lessons]
    if (design is None or linked_syllabus(design) != syllabus.ref or any(n is None for n in nodes) or
            tuple(link.key for link in artifact.lessons) != tuple(l.key for l in artifact.draft.lessons()) or
            [n.fields['name'] for n in nodes] != [l.title for l in artifact.draft.lessons()]):
        raise ValueError('Teacher syllabus mapping differs from its reviewed outline')
    checked(artifact.draft)
    return artifact, receipt, saved
