"""Production authoring selections over the existing ALM review lifecycle.

These synchronous host operations do no model/retrieval work. Reservation,
validated candidates and replay result share one SQLite write transaction.
"""

from dataclasses import replace
import hashlib
from uuid import uuid4

from typing import Literal

from pydantic import Field, model_validator

from aimpro.syllabus_state import resolve_artifact
from learning.authoring import (ArtifactSelection, ProjectManifest, ReviewReceipt,
                                dependency_findings, review_receipt, _exact)
from learning.context import LearningRequest, references
from learning.contracts import Entity, EntityRef, Finding, Record, Text, make_entity, entity_data
from learning.decisions import create_proposal, save_proposal, proposal_candidates
from learning.help import default_helps, design_activities, help_fields, help_rule_id, read_condition
from learning.metamodel import validate_entity
from learning.policies import authorize
from learning.store import StateConflict, canonical
from learning import teacher_syllabus


REQUIRED_KINDS = ('SOURCE', 'SYLLABUS', 'ASSESSMENT', 'TEACHER_CONTENT', 'TRAINER_CONTENT')
# The generators read a Curator syllabus and its WP3 evidence; a teacher-led course's content comes with S18/S19.
TEACHER_LED_GENERATORS = ('The content generators need a Curator syllabus with its sources; '
                          "a teacher-led course's content is written by its teacher (S18)")


class ProjectInitialization(Record):
    project_id: Text
    base_context: EntityRef
    syllabus: EntityRef


class ProjectRevision(Record):
    project: EntityRef
    base_context: EntityRef
    design: EntityRef
    artifacts: tuple[ArtifactSelection, ...] = ()
    candidates: tuple[Entity, ...] = ()
    explanation: Text
    # A new learner help rule (D45), supplied among the candidates; ``None`` keeps the project's own.
    learner_help: EntityRef | None = None

    @model_validator(mode='after')
    def changes_something(self):
        if not self.artifacts and self.learner_help is None:
            raise ValueError('A project revision selects at least one artifact or a new learner help')
        return self


class CompletionRules(Record):
    """Put :data:`COMPLETION_RULE` on every process node of the exact project's current design."""
    project: EntityRef
    base_context: EntityRef


# The one completion rule the host proposes (S09c2): process completion only, decided by a person.
COMPLETION_RULE = {
    'purpose': 'Complete this process node only when every direct child is COMPLETED.',
    'condition': 'Every direct child status equals COMPLETED.',
    'outcome': 'Process completion only; no acquisition, grade or verification.',
    'unknownBehavior': 'Missing statuses remain UNKNOWN.',
    'approvalRequirement': 'Explicit human-reviewed configuration'}
COMPLETION_EXPLANATION = 'Explicit reviewed completion rules for the composite design; generated content unchanged.'


class HelpChoice(Record):
    """The helps on for one activity of the design, by its id; none means the activity offers no help."""
    activity: Text
    helps: tuple[Literal['SOCRATIC', 'TEACHER'], ...] = ()


class LearnerHelp(Record):
    """The help a learner may ask from every activity of the exact project's current design (D45)."""
    project: EntityRef
    base_context: EntityRef
    activities: tuple[HelpChoice, ...]


HELP_EXPLANATION = ("The help a learner may ask from each activity page (D45): the Socratic coach, the Teacher, "
                    "both or none. Course content unchanged.")


class ActivityHelp(Record):
    """One activity of the design as the teacher chooses its help: where it is, what it asks and the helps on."""
    activity: EntityRef
    unit: Text
    intent: Text
    instruction: Text
    helps: tuple[Literal['SOCRATIC', 'TEACHER'], ...]
    default_helps: tuple[Literal['SOCRATIC', 'TEACHER'], ...]


class LearnerHelpView(Record):
    """The helps of the project's current design: the teacher's choice (``rule``), else the defaults (D45)."""
    project: EntityRef
    design: EntityRef
    rule: EntityRef | None = None
    activities: tuple[ActivityHelp, ...]


class ProjectProposal(Record):
    proposal: EntityRef
    project: EntityRef
    domain: EntityRef
    design: EntityRef


class ArtifactInspection(Record):
    selection: ArtifactSelection
    receipt: ReviewReceipt | None = None
    approval_error: str | None = None


class ProjectInspection(Record):
    project: EntityRef
    manifest: ProjectManifest
    receipt: ReviewReceipt | None = None
    approval_error: str | None = None
    artifacts: tuple[ArtifactInspection, ...]
    stale_dependencies: tuple[Finding, ...]


def _identity(context_id, project_id):
    return 'authoring-project:' + hashlib.sha256(canonical([context_id, project_id]).encode()).hexdigest()


def _authorize(context):
    root = context.snapshot.context
    authorize(context.policy, context.request.subject_key, 'propose', root.ref)
    roles = set(context.participant.fields['roles']) & set(context.policy.subjects[context.request.subject_key].roles)
    if not roles & {'CONTENT_RESPONSIBLE', 'ADMINISTRATOR'}:
        raise ValueError('Project authoring requires content authority')


def _draft(context):
    if (context.snapshot.context.fields['mode'], context.snapshot.context.fields['status']) != ('PREPARATION', 'DRAFT'):
        raise ValueError('Project changes require a PREPARATION DRAFT context')


def _selected(store, context, project_id):
    """Find the direct catalogue entry, never a historical transitive reference."""
    identity = _identity(context.snapshot.context.id, project_id)
    found = []
    for model_ref in context.snapshot.context.fields['models']:
        model = context.snapshot.get(model_ref)
        if model.id == identity + ':model':
            found.extend(context.snapshot.get(r) for r in model.fields['definitions'] if r['id'] == identity)
    if len(found) != 1:
        raise ValueError('Project requires one current catalogue selection')
    return found[0]


def _manifest(resource, context):
    manifest = ProjectManifest.model_validate_json(resource.fields['contentOrLocator'])
    if (manifest.authoring_context != context.snapshot.context.id or
            resource.id != _identity(manifest.authoring_context, manifest.project_id)):
        raise ValueError('Project identity or owning context differs')
    return manifest


def _project(store, context, project_ref):
    _exact(project_ref, 'Resource')
    resource = store.read(project_ref, owner=context.snapshot.context.id)
    manifest = _manifest(resource, context)
    if _selected(store, context, manifest.project_id).ref != project_ref:
        raise StateConflict('Project revision is no longer selected')
    return resource, manifest


def _coverage(store, context, selection):
    resource = context.snapshot.get(selection.resource)
    receipt = review_receipt(store, context, resource)
    proposal = store.read(receipt.proposal, owner=context.snapshot.context.id)
    if not set(selection.definitions) <= {c.ref for c in proposal_candidates(store, proposal)}:
        raise ValueError('Artifact definitions were not reviewed with its exact resource')
    return receipt


def _persist(service, context, manifest, candidates, explanation):
    root = context.snapshot.context
    identity = _identity(root.id, manifest.project_id)
    version = uuid4().hex
    def make(kind, key, fields):
        return validate_entity(entity_data(make_entity(kind, key, fields, version=version,
            origin='GENERATED_PROPOSAL', responsible=context.request.subject_key)), context.contract)
    project = make('Resource', identity, {
        'title': 'Authoring project: ' + manifest.project_id,
        'topics': context.snapshot.get(next(a.resource for a in manifest.artifacts if a.kind == 'SYLLABUS')).fields['topics'],
        'contentOrLocator': manifest.model_dump_json(),
        'derivedFrom': [a.resource.model_dump() for a in manifest.artifacts],
        'usageConditions': 'Authoring selection only; release and delivery require separate review.'})
    entities = {**context.snapshot.entities, **{c.ref: c for c in candidates}, project.ref: project}
    # Follow exact definitions, rather than retaining the latest entity by id.
    pending = [project.ref, manifest.design, *(a.resource for a in manifest.artifacts),
               *(r for a in manifest.artifacts for r in a.definitions),
               *((manifest.learner_help,) if manifest.learner_help else ())]
    closure = {}
    while pending:
        reference = pending.pop()
        _exact(reference)
        if reference in closure:
            continue
        value = entities.get(reference)
        if value is None or context.contract.entity_types[value.type]['instanceLayer'] != 'domain_configuration':
            raise ValueError('Project closure requires authorized domain definitions')
        closure[reference] = value
        pending.extend(references(value.fields))
    if not {c.ref for c in candidates} <= closure.keys():
        raise ValueError('Candidate definitions must belong to the selected project closure')
    domain = make('DomainModel', identity + ':model', {
        'name': 'Authoring project: ' + manifest.project_id, 'scope': 'Exact reviewed authoring selection',
        'topics': [r.model_dump() for r in closure if r.type == 'Topic'],
        'outcomes': [r.model_dump() for r in closure if r.type == 'LearningOutcome'],
        'definitions': [r.model_dump() for r in closure]})
    updated = root.model_copy(update={'version': version, 'provenance': project.provenance,
        'fields': {**root.fields, 'learningDesign': manifest.design.model_dump(),
            'models': [*[m for m in root.fields['models'] if m['id'] != domain.id], domain.ref.model_dump()]}})
    all_candidates = (*candidates, project, domain, updated)
    proposal = create_proposal(context, (root.ref,), all_candidates, explanation)
    save_proposal(service.store, context, proposal, all_candidates)
    return ProjectProposal(proposal=proposal.ref, project=project.ref, domain=domain.ref, design=manifest.design)


def _initialize(store, context, command):
    root = context.snapshot.context
    identity = _identity(root.id, command.project_id)
    if any(m['id'] == identity + ':model' for m in root.fields['models']):
        raise StateConflict('Project already exists')
    if _teacher_led(store, context, command.syllabus):
        context, artifacts, design, required = _teacher_selection(store, context, command.syllabus)
    else:
        (context, artifacts, design), required = _curator_selection(store, context, command.syllabus), REQUIRED_KINDS
    manifest = ProjectManifest(project_id=command.project_id, authoring_context=root.id,
        design=design, required_kinds=required, artifacts=artifacts)
    return context, manifest


def _teacher_led(store, context, syllabus_ref):
    """Whether ``syllabus_ref`` is the teacher's own structure (S16) rather than a Curator syllabus."""
    try:
        resource = store.read(EntityRef.model_validate(syllabus_ref), owner=context.snapshot.context.id)
    except ValueError:
        return False
    return teacher_syllabus.artifact_of(resource) is not None


def _teacher_selection(store, context, syllabus_ref):
    """A teacher-led project: the applied teacher syllabus alone, no SOURCE; the required kinds follow the
    activities its lessons plan (owner, 2 January 2027)."""
    artifact, _, saved = teacher_syllabus.resolve_artifact(store, context, syllabus_ref)
    syllabus = next(c for c in saved if c.ref == EntityRef.model_validate(syllabus_ref))
    definitions = tuple(c.ref for c in saved if c.type not in {'DomainModel', 'ExecutionContext'}
                        and c.ref != syllabus.ref)
    context = replace(context, snapshot=replace(context.snapshot,
        entities={**context.snapshot.entities, **{c.ref: c for c in saved}}))
    artifacts = (ArtifactSelection(key='syllabus', kind='SYLLABUS', resource=syllabus.ref, definitions=definitions),)
    return context, artifacts, artifact.outline, teacher_syllabus.required_kinds(artifact.draft)


def _curator_selection(store, context, syllabus_ref):
    root = context.snapshot.context
    approved = resolve_artifact(store, context, syllabus_ref)
    syllabus = store.read(approved.syllabus, owner=root.id)
    source = store.read(approved.artifact.source_snapshot, owner=root.id)
    saved = proposal_candidates(store, store.read(approved.proposal, owner=root.id))
    definitions = tuple(c.ref for c in saved if c.type not in {'DomainModel', 'ExecutionContext'}
                        and c.ref not in {syllabus.ref, source.ref})
    # Historical Curator definitions are accessible only through the proved owning proposal.
    context = replace(context, snapshot=replace(context.snapshot,
        entities={**context.snapshot.entities, **{c.ref: c for c in saved}}))
    artifacts = (
        ArtifactSelection(key='source', kind='SOURCE', resource=source.ref),
        ArtifactSelection(key='syllabus', kind='SYLLABUS', resource=syllabus.ref,
            depends_on=(source.ref,), definitions=definitions))
    return context, artifacts, approved.artifact.outline


def _revision_manifest(store, context, command):
    resource, previous = _project(store, context, command.project)
    review_receipt(store, context, resource)
    for selection in previous.artifacts:
        _coverage(store, context, selection)
    _exact(command.design, 'LearningDesign')
    candidates = tuple(validate_entity(entity_data(c), context.contract) for c in command.candidates)
    if len({c.ref for c in candidates}) != len(candidates):
        raise ValueError('Candidate references must be unique')
    for candidate in candidates:
        _exact(candidate.ref)
        if (context.contract.entity_types[candidate.type]['instanceLayer'] != 'domain_configuration' or
                candidate.type == 'DomainModel'):
            raise ValueError('Only artifact and design domain definitions may be supplied')
        try:
            existing = store.read(candidate.ref, owner=context.snapshot.context.id)
        except ValueError:
            existing = None
        if existing is not None and existing != candidate:
            raise ValueError('An active immutable definition cannot be overwritten')
    selected = {a.key: a for a in previous.artifacts}
    updated_keys = set()
    by_ref = {c.ref: c for c in candidates}
    for artifact in command.artifacts:
        if artifact.key in updated_keys:
            raise ValueError('Update slots must be unique')
        updated_keys.add(artifact.key)
        old = selected.get(artifact.key)
        if artifact.kind in {'SOURCE', 'SYLLABUS'}:
            if artifact.key != artifact.kind.lower() or old == artifact:
                raise ValueError('Curator updates require a changed canonical source/syllabus slot')
            selected[artifact.key] = artifact
            continue
        if old and (old.kind != artifact.kind or old.resource.id != artifact.resource.id or old.resource == artifact.resource):
            raise ValueError('Artifact updates require the same slot, kind and identity with a new version')
        if artifact.resource not in by_ref or not set(artifact.definitions) <= by_ref.keys():
            raise ValueError('Updated artifact and definitions must be supplied for joint review')
        if not artifact.depends_on or not set(artifact.depends_on) <= set(references(by_ref[artifact.resource].fields.get('derivedFrom', []))):
            raise ValueError('Artifact dependencies require explicit exact input lineage')
        selected[artifact.key] = artifact
    required = previous.required_kinds
    if updated_keys & {'source', 'syllabus'} and _teacher_led(store, context, selected['syllabus'].resource):
        # A teacher-led project has no SOURCE; a new structure brings the kinds its lessons now plan.
        context, expected, _, required = _teacher_selection(store, context, selected['syllabus'].resource)
        if 'source' in selected or 'SOURCE' in previous.required_kinds or (selected['syllabus'],) != expected:
            raise ValueError('A teacher-led project selects one exact applied teacher syllabus and no source')
    elif updated_keys & {'source', 'syllabus'}:
        context, expected, _ = _curator_selection(store, context, selected['syllabus'].resource)
        if (selected['source'], selected['syllabus']) != expected:
            raise ValueError('Source/syllabus selections must match one exact approved Curator payload')
    for key in updated_keys - {'source', 'syllabus'}:
        if selected['syllabus'].resource not in selected[key].depends_on:
            raise ValueError('Authored artifacts must depend on the selected approved syllabus')
    learner_help = previous.learner_help
    if command.learner_help is not None:
        rule = by_ref.get(command.learner_help)
        if rule is None or command.learner_help == previous.learner_help:
            raise ValueError('A new learner help rule must be supplied for joint review')
        _check_help(context, command.design, rule, by_ref)
        learner_help = command.learner_help
    manifest = previous.model_copy(update={'previous': resource.ref, 'design': command.design,
                                           'artifacts': tuple(selected.values()), 'learner_help': learner_help,
                                           'required_kinds': required})
    manifest = ProjectManifest.model_validate(manifest.model_dump())
    if any(f.target in updated_keys for f in dependency_findings(manifest)):
        raise StateConflict('New artifacts use missing, stale or cyclic dependencies')
    return context, manifest, candidates


def _completion_revision(store, context, command):
    """The project revision that puts the completion rule on every node of the current design.

    A revision selects at least one artifact: the Trainer content is selected again at a new version with
    unchanged fields, as nothing depends on it; its definitions are reviewed again with it.
    """
    _, manifest = _project(store, context, command.project)
    trainer = next((a for a in manifest.artifacts if a.kind == 'TRAINER_CONTENT'), None)
    if trainer is None:
        raise ValueError('Completion rules require the Trainer content of the project')
    snapshot = context.snapshot
    version = uuid4().hex
    def make(kind, key, fields):
        return validate_entity(entity_data(make_entity(kind, key, fields, version=version,
            origin='GENERATED_PROPOSAL', responsible=context.request.subject_key)), context.contract)
    created = []
    def ruled(node_ref):
        node = snapshot.get(node_ref)
        children = [ruled(r) for r in node.fields['children']]
        rule = make('RuleDefinition', 'completion-rule:' + node.id, {**COMPLETION_RULE,
            'inputs': [r['id'] for r in (*node.fields['children'], *node.fields['activities'])]})
        updated = make('ProcessNode', node.id, {**node.fields, 'children': [c.ref.model_dump() for c in children],
                                                'completionRule': rule.ref.model_dump()})
        created.extend((rule, updated))
        return updated
    design = snapshot.get(manifest.design)
    design = make('LearningDesign', design.id, {**design.fields, 'root': ruled(design.fields['root']).ref.model_dump()})
    artifact = snapshot.get(trainer.resource).model_copy(update={'version': version})
    return ProjectRevision(project=command.project, base_context=command.base_context, design=design.ref,
        artifacts=(trainer.model_copy(update={'resource': artifact.ref}),),
        candidates=(artifact, *(snapshot.get(r) for r in trainer.definitions), *created, design),
        explanation=COMPLETION_EXPLANATION)


def _check_help(context, design_ref, rule, supplied):
    """A learner help rule names each activity of the design once, in course order, with known helps only."""
    entities = {**context.snapshot.entities, **supplied}
    get = lambda ref: entities[EntityRef.model_validate(ref)]
    try:
        order = [activity.id for _, activity in design_activities(get, design_ref)]
    except KeyError:
        raise ValueError('The learner help needs the exact design and its activities') from None
    if rule.id != help_rule_id(design_ref.id) or list(read_condition(rule)) != order:
        raise ValueError('The learner help names each activity of the design once, in course order')


def _help_revision(store, context, command):
    """The project revision that records the teacher's help per activity of the current design (D45)."""
    _, manifest = _project(store, context, command.project)
    get = context.snapshot.get
    order = [activity.id for _, activity in design_activities(get, manifest.design)]
    chosen = {choice.activity: choice.helps for choice in command.activities}
    if len(chosen) != len(command.activities) or list(chosen) != order:
        raise ValueError('Choose the help of every activity of the course design once, in course order')
    if not order:
        raise ValueError('The course design has no activity to choose a help for')
    rule = validate_entity(entity_data(make_entity('RuleDefinition', help_rule_id(manifest.design.id),
        help_fields(chosen), version=uuid4().hex, origin='GENERATED_PROPOSAL',
        responsible=context.request.subject_key)), context.contract)
    return ProjectRevision(project=command.project, base_context=command.base_context, design=manifest.design,
                           candidates=(rule,), explanation=HELP_EXPLANATION, learner_help=rule.ref)


def learner_help_view(service, context_id, subject_key, project_id) -> LearnerHelpView:
    """The activities of the project's current design with the help on each, for the teacher to choose (D45)."""
    with service.store.read_transaction():
        context = service._context(context_id, subject_key)
        _authorize(context)
        resource = _selected(service.store, context, project_id)
        manifest = _manifest(resource, context)
        get = context.snapshot.get
        chosen = read_condition(get(manifest.learner_help)) if manifest.learner_help else {}
        activities = []
        for unit, activity in design_activities(get, manifest.design):
            defaults = default_helps(activity.fields['intent'])
            activities.append(ActivityHelp(activity=activity.ref, unit=unit.fields['name'],
                intent=activity.fields['intent'], instruction=activity.fields['instruction'],
                helps=chosen.get(activity.id, defaults), default_helps=defaults))
        return LearnerHelpView(project=resource.ref, design=manifest.design, rule=manifest.learner_help,
                               activities=tuple(activities))


def propose_project(service, context_id, subject_key, command, request_id):
    payload = canonical({'operation': type(command).__name__, 'subject_key': subject_key,
                         'command': command.model_dump(mode='json')})
    with service.store.write_transaction():
        context = service._context(context_id, subject_key)
        _authorize(context)
        LearningRequest(request_id=request_id, subject_key=subject_key,
            context_ref=command.base_context, text='Propose authoring project', intent='STATE')
        _exact(command.base_context, 'ExecutionContext')
        if command.base_context.id != context_id:
            raise ValueError('Base context belongs to another context')
        cached = service.store.request_result(request_id, context_id, payload)
        if cached is not None:
            return ProjectProposal.model_validate(cached)
        if command.base_context != context.snapshot.context.ref:
            raise StateConflict('Project request context is stale')
        _draft(context)
        service.store.reserve_request(request_id, context_id, payload)
        if isinstance(command, ProjectInitialization):
            context, manifest = _initialize(service.store, context, command)
            result = _persist(service, context, manifest, (),
                "Initialize a project from the teacher's exact approved/applied course structure."
                if 'SOURCE' not in manifest.required_kinds else
                'Initialize a project from the exact approved/applied Curator syllabus.')
        else:
            if isinstance(command, CompletionRules):
                command = _completion_revision(service.store, context, command)
            elif isinstance(command, LearnerHelp):
                command = _help_revision(service.store, context, command)
            context, manifest, candidates = _revision_manifest(service.store, context, command)
            result = _persist(service, context, manifest, candidates, command.explanation)
        service.store.finish_request(request_id, context_id, result.model_dump(mode='json'))
        return result


def inspect_project(service, context_id, subject_key, project_id):
    with service.store.read_transaction():
        context = service._context(context_id, subject_key)
        _authorize(context)
        resource = _selected(service.store, context, project_id)
        manifest = _manifest(resource, context)
        receipt, error = None, None
        try:
            receipt = review_receipt(service.store, context, resource)
        except ValueError:
            error = 'Current approval/application or reviewer authority is invalid.'
        artifacts = []
        for selection in manifest.artifacts:
            try:
                artifacts.append(ArtifactInspection(selection=selection, receipt=_coverage(service.store, context, selection)))
            except ValueError:
                artifacts.append(ArtifactInspection(selection=selection,
                    approval_error='Exact artifact approval/application or definition coverage is invalid.'))
        return ProjectInspection(project=resource.ref, manifest=manifest, receipt=receipt,
            approval_error=error, artifacts=tuple(artifacts), stale_dependencies=dependency_findings(manifest))


def approved_project_syllabus(service, context_id, subject_key, project_ref):
    with service.store.read_transaction():
        context = service._context(context_id, subject_key)
        _authorize(context)
        resource, manifest = _project(service.store, context, project_ref)
        review_receipt(service.store, context, resource)
        syllabuses = [a for a in manifest.artifacts if a.kind == 'SYLLABUS']
        if len(syllabuses) != 1 or any(f.target == syllabuses[0].key for f in dependency_findings(manifest)):
            raise ValueError('Project requires one fresh approved syllabus selection')
        _coverage(service.store, context, syllabuses[0])
        if _teacher_led(service.store, context, syllabuses[0].resource):
            raise ValueError(TEACHER_LED_GENERATORS)
        return resolve_artifact(service.store, context, syllabuses[0].resource)


def validate_project_application(store, context, candidates):
    """Recheck host project contracts under the application's SQLite write lock.

    Generic ALM proposals remain available. Reserved project identities must also
    satisfy this contract, including when submitted through the generic CLI.
    """
    projects = [c for c in candidates if c.type == 'Resource' and c.id.startswith('authoring-project:')]
    updated = next((c for c in candidates if c.type == 'ExecutionContext'), context.snapshot.context)
    old_models = {r['id']: r for r in context.snapshot.context.fields['models']
                  if r['id'].startswith('authoring-project:')}
    new_models = {r['id']: r for r in updated.fields['models']
                  if r['id'].startswith('authoring-project:')}
    for identity in old_models.keys() | new_models.keys():
        if old_models.get(identity) != new_models.get(identity):
            if not any(p.id + ':model' == identity for p in projects):
                raise ValueError('Project catalogue changes require a new reviewed project revision')
    for domain in (c for c in candidates if c.type == 'DomainModel' and c.id.startswith('authoring-project:')):
        if not any(p.id + ':model' == domain.id for p in projects):
            raise ValueError('Reserved project catalogues require their reviewed manifest')
    if not projects:
        return
    _authorize(context)
    _draft(context)
    for project in projects:
        pinned = ProjectManifest.model_validate_json(project.fields['contentOrLocator'])
        if pinned.authoring_context != context.snapshot.context.id:
            if store.read(project.ref, owner=context.snapshot.context.id) != project:
                raise ValueError('Foreign projects can only reuse an existing immutable definition')
            continue
        manifest = _manifest(project, context)
        if manifest.previous is None:
            syllabuses = [a for a in manifest.artifacts if a.kind == 'SYLLABUS']
            if len(syllabuses) != 1:
                raise ValueError('Initialization requires one selected Curator syllabus')
            _, expected = _initialize(store, context, ProjectInitialization(
                project_id=manifest.project_id, base_context=context.snapshot.context.ref,
                syllabus=syllabuses[0].resource))
        else:
            _, previous = _project(store, context, manifest.previous)
            prior = {a.key: a for a in previous.artifacts}
            updates = tuple(a for a in manifest.artifacts if prior.get(a.key) != a)
            supplied = tuple(c for c in candidates if c.type not in {'ExecutionContext', 'DomainModel'}
                             and c not in projects)
            _, expected, _ = _revision_manifest(store, context, ProjectRevision(project=manifest.previous,
                base_context=context.snapshot.context.ref, design=manifest.design,
                artifacts=updates, candidates=supplied, explanation='Revalidate reviewed project application',
                learner_help=manifest.learner_help if manifest.learner_help != previous.learner_help else None))
        if expected != manifest:
            raise ValueError('Reviewed project differs from its exact host-validated selection')
        domain = next((c for c in candidates if c.type == 'DomainModel' and c.id == project.id + ':model'), None)
        updated = next((c for c in candidates if c.type == 'ExecutionContext'), None)
        required = {project.ref, manifest.design, *(a.resource for a in manifest.artifacts),
                    *(r for a in manifest.artifacts for r in a.definitions),
                    *((manifest.learner_help,) if manifest.learner_help else ())}
        if (domain is None or updated is None or
                not required <= set(references(domain.fields['definitions'])) or
                domain.ref.model_dump() not in updated.fields['models'] or
                updated.fields.get('learningDesign') != manifest.design.model_dump() or
                (updated.fields['mode'], updated.fields['status']) != ('PREPARATION', 'DRAFT')):
            raise ValueError('Project application requires its reviewed catalogue and draft context')
