"""Simulated role adapters for the executable architecture specification.

Only model/retrieval outputs are fixtures in the full cycle. ProductionAuthoring
runs the actual dedicated generators and the production release, delivery-import
and activation commands. The older SimulatedAuthoring definition builders remain
for isolated project-bundle tests.
"""

import json
import logging
from pathlib import Path
from types import SimpleNamespace

from aimpro.audit import DEFAULT_PROJECT
from learning.authoring import ArtifactSelection, review_receipt
from learning.projects import CompletionRules, ProjectInitialization, ProjectRevision
from learning.releases import BindingSelection, DeliveryImport, ReleaseCommand
from learning.context import LearningRequest
from learning.contracts import EntityRef, entity_data, make_entity
from learning.decisions import proposal_candidates
from learning.metamodel import load_contract, validate_entity
from learning.outputs import Citation, LearningResponse, ProposedChange, SemanticReview, WorkerOutput
from learning.planning import Capability, LearningPlanDraft, LearningStepDraft
from learning.policies import RuleBinding, TrustedPolicy
from learning.store import canonical
from tests.syllabus_fixtures import Curator, Reviewer
from tests.test_aimpro_retrieval import KEY, response as corpus_response


ROOT = Path(__file__).resolve().parents[1]
AUTH = 'architecture-authoring'
DELIVERY = 'architecture-delivery'
DELIVERY_TWO = 'architecture-delivery-2'


def ref(entity):
    return entity.ref.model_dump()


def entity(kind, identity, fields, version='1'):
    return validate_entity(entity_data(make_entity(kind, identity, fields, version=version,
        origin='GENERATED_PROPOSAL', responsible='simulated-authoring-adapter')), load_contract())


def trusted_policy():
    return TrustedPolicy.model_validate({
        'policy_ref': {'type': 'PolicySet', 'id': 'architecture-policy', 'version': '1'},
        'subjects': {
            'admin': {'roles': ['ADMINISTRATOR', 'CONTENT_RESPONSIBLE', 'ASSESSOR'],
                'actions': {key: ['read', 'bootstrap', 'propose', 'decide', 'apply', 'interact'] for key in (AUTH, DELIVERY, DELIVERY_TWO)}},
            'learner': {'roles': ['LEARNER'], 'actions': {key: ['read', 'interact', 'submit'] for key in (DELIVERY, DELIVERY_TWO)}}},
        'scopes': {
            'wp3': {'contexts': [AUTH], 'subjects': ['admin'], 'sources': ['wp3']},
            'delivery': {'contexts': [DELIVERY], 'subjects': ['admin', 'learner'],
                'activities': ['course:explain', 'course:practice', 'course:assess'], 'sources': [],
                'resources': [KEY, canonical(['course:teacher-text', '1']), canonical(['course:trainer-text', '1'])]}},
        'rule_bindings': [{'rule': {'type': 'RuleDefinition', 'id': 'course:' + key, 'version': '1'},
                           'handler': 'all_completed'} for key in ('phase-rule', 'unit-rule')]})


class SimulatedAuthoring:
    """Deterministic host adapters for future Evaluator/Teacher/Trainer outputs."""
    def __init__(self, service):
        self.service = service
        self.events = []
        self.definitions = {}
        self.project = None
        self.stage = 0

    def context(self):
        return self.service._context(AUTH, 'admin')

    def review_and_apply(self, context_id, proposal, operation, service=None):
        service = service or self.service
        service.decide(context_id, 'admin', proposal.ref, 'APPROVE',
            'Explicit synthetic test decision after inspecting the exact candidate payload')
        return service.apply(context_id, 'admin', proposal.ref, operation)

    def curator(self, units=1):
        """Apply a Curator syllabus of ``units`` units on the first target and initialize the project."""
        curator, reviewer = Curator(), Reviewer()
        unit = curator.value.units[0].model_copy(update={'planned_intents': ('EXPLAIN', 'PRACTICE', 'ASSESS')})
        curator.value = curator.value.model_copy(update={'units': tuple(
            unit.model_copy(update={'key': f'{unit.key}-{n:02d}'}) if n else unit for n in range(units))})
        result = self.service.generate_aimpro_syllabus(AUTH, 'admin', DEFAULT_PROJECT,
            request_id='architecture-curator', authoring_factory=lambda: (curator, reviewer, None),
            source_scope='wp3', query='prompting', k=3, search_factory=lambda: lambda *a, **kw: corpus_response())
        proposal = self.service.store.read(result.proposal_refs[0], owner=AUTH)
        saved = proposal_candidates(self.service.store, proposal)
        self.events.extend(['CURATOR', 'LEAD_REVIEW'])
        self.review_and_apply(AUTH, proposal, 'approve-syllabus')
        self.syllabus = next(e for e in saved if e.type == 'Resource' and e.id.endswith(':syllabus'))
        self.source = next(e for e in saved if e.type == 'Resource' and e.id.endswith(':source-snapshot'))
        self.outcome = next(e for e in saved if e.type == 'LearningOutcome')
        self.topic = next(e for e in saved if e.type == 'Topic' and not e.id.startswith('corpus-topic:'))
        self.corpus = next(e for e in saved if e.id == 'wp3:test')
        self.outline = next(e for e in saved if e.type == 'LearningDesign')
        self.initial_receipt = self.service.approved_aimpro_syllabus(AUTH, 'admin', self.outline.ref)
        self.base_domain = next(e for e in saved if e.type == 'DomainModel')
        for e in saved:
            if e.type not in {'ExecutionContext', 'DomainModel', 'Topic', 'LearningOutcome'}:
                self.definitions[e.id] = e
        result = self.service.initialize_authoring_project(AUTH, 'admin',
            ProjectInitialization(project_id='synthetic-course',
                base_context=self.service.store.read_context(AUTH).ref, syllabus=self.syllabus.ref),
            request_id='initialize-project')
        initialization = self.service.store.read(result.proposal, owner=AUTH)
        self.review_and_apply(AUTH, initialization, 'initialize-project')
        self.project = self.service.store.read(result.project, owner=AUTH)
        self.domain = self.service.store.read(result.domain, owner=AUTH)
        self.design = self.outline
        return proposal

    def assessment(self, version='1'):
        self.service.approved_project_syllabus(AUTH, 'admin', self.project.ref)
        self.events.append('EVALUATOR_AUTHORING')
        requirement = entity('ResourceRequirement', 'course:assess-source', {
            'purpose': 'Review the exact source for a fictional assessment response.',
            'outcomes': [ref(self.outcome)], 'mandatory': True, 'constraints': ['Use fictional data only.']})
        activity_ref = EntityRef(type='ActivityDefinition', id='course:assess', version=version)
        rubric = entity('Rubric', 'course:rubric', {
            'name': 'Synthetic prompt clarity rubric', 'criteria': [{
                'key': 'clarity', 'description': 'The task and fictional audience are identifiable.',
                'outcomes': [ref(self.outcome)], 'levels': [
                    {'key': 'unclear', 'descriptor': 'The business task cannot be identified.'},
                    {'key': 'clear', 'descriptor': 'The task, fictional audience and desired tone are stated.' +
                        (' Two prompting choices are also explained.' if version != '1' else '')}]}]}, version)
        spec = entity('AssessmentSpecification', 'course:assessment', {
            'outcomes': [ref(self.outcome)], 'activities': [activity_ref.model_dump()],
            'rubric': ref(rubric), 'allowedEvidence': ['CRITERIA_BASED_PRODUCT'],
            'administrationConstraints': ['Synthetic input only; no pass threshold or acquisition rule.']}, version)
        activity = entity('ActivityDefinition', activity_ref.id, {
            'instruction': 'Submit a fictional business prompt and explain two choices for formative assessment.',
            'intent': 'ASSESS', 'format': 'CRITERIA_BASED_PRODUCT', 'outcomes': [ref(self.outcome)],
            'resourceRequirements': [ref(requirement)], 'assessmentSpec': ref(spec),
            'expectedEvidence': ['CRITERIA_BASED_PRODUCT']}, version)
        artifact = entity('Resource', 'course:assessment-artifact', {
            'title': 'Simulated Evaluator assessment design', 'topics': [ref(self.topic)],
            'contentOrLocator': canonical({'activity': ref(activity), 'specification': ref(spec), 'rubric': ref(rubric)}),
            'derivedFrom': [ref(self.syllabus)], 'usageConditions': 'Synthetic design pending explicit review.'}, version)
        return artifact, (requirement, rubric, spec, activity), (self.syllabus.ref,)

    def content(self, role, assessment, version='1'):
        self.service.approved_project_syllabus(AUTH, 'admin', self.project.ref)
        review_receipt(self.service.store, self.context(), assessment)
        self.events.append(role.upper() + '_AUTHORING')
        teaching = role == 'teacher'
        text = ('Synthetic thinking-aloud transcript: “Write a reminder” omits its audience. '
                'I add fictional customer Alex, invoice EXAMPLE-01 and a polite tone. '
                'The task and desired response are now explicit.') if teaching else (
                'Synthetic worksheet: state the business task; name fictional customer Alex and '
                'invoice EXAMPLE-01; choose a polite tone; write a prompt; explain two choices. '
                'Check task and audience against the supplied clarity criterion.')
        if version != '1':
            text += ' Explain how each of your two choices makes the task or audience clearer.'
        material = entity('Resource', 'course:' + role + '-text', {
            'title': 'Synthetic ' + role + ' material', 'contentOrLocator': text,
            'topics': [ref(self.topic)], 'outcomes': [ref(self.outcome)],
            'derivedFrom': [ref(self.corpus)], 'usageConditions': 'Synthetic teaching material; bind explicitly before use.'}, version)
        requirement = entity('ResourceRequirement', 'course:' + role + '-source', {
            'purpose': 'Use the complete reviewed ' + role + ' material.',
            'outcomes': [ref(self.outcome)], 'mandatory': True, 'constraints': ['Use fictional data only.']})
        activity = entity('ActivityDefinition', 'course:' + ('explain' if teaching else 'practice'), {
            'instruction': 'Compare the weak and improved fictional prompts.' if teaching else
                'Write a fictional reminder prompt and explain two choices using the complete worksheet.',
            'intent': 'EXPLAIN' if teaching else 'PRACTICE',
            'format': 'EXPOSITION' if teaching else 'CRITERIA_BASED_PRODUCT',
            'outcomes': [ref(self.outcome)], 'resourceRequirements': [ref(requirement)],
            'expectedEvidence': [] if teaching else ['CRITERIA_BASED_PRODUCT']}, version)
        artifact = entity('Resource', 'course:' + role + '-artifact', {
            'title': 'Simulated ' + role + ' content package', 'topics': [ref(self.topic)],
            'contentOrLocator': canonical({'activity': ref(activity), 'material': ref(material)}),
            'derivedFrom': [ref(self.syllabus), ref(assessment)],
            'usageConditions': 'Authoring manifest; not learner permission.'}, version)
        return artifact, (requirement, material, activity), (self.syllabus.ref, assessment.ref)

    def stage_output(self, kind, output):
        artifact, definitions, dependencies = output
        self.stage += 1
        version = str(self.stage)
        selected = ArtifactSelection(key=kind.lower(), kind=kind, resource=artifact.ref,
            depends_on=dependencies, definitions=tuple(e.ref for e in definitions))
        self.definitions.update({e.id: e for e in (artifact, *definitions)})
        activities = [self.definitions[key] for key in ('course:explain', 'course:practice', 'course:assess') if key in self.definitions]
        rules = [entity('RuleDefinition', 'course:' + key, {
            'purpose': 'Require observed completion of every direct child.',
            'inputs': ['Direct child statuses'], 'condition': 'all_completed', 'outcome': 'COMPLETED',
            'unknownBehavior': 'UNKNOWN', 'approvalRequirement': 'Explicit human configuration'})
            for key in ('phase-rule', 'unit-rule')]
        unit = entity('ProcessNode', 'course:unit', {'name': 'Synthetic prompting unit', 'kind': 'UNIT',
            'outcomes': [ref(self.outcome)], 'activities': [ref(a) for a in activities],
            'completionRule': ref(rules[1])}, version)
        phase = entity('ProcessNode', 'course:phase', {'name': 'Synthetic workshop', 'kind': 'PHASE',
            'composition': 'SEQUENTIAL', 'outcomes': [ref(self.outcome)], 'children': [ref(unit)],
            'completionRule': ref(rules[0])}, version)
        design = entity('LearningDesign', 'course:design', {'name': 'Evolving synthetic design',
            'root': ref(phase), 'outcomes': [ref(self.outcome)],
            'assessmentSpecs': [ref(self.definitions['course:assessment'])]}, version)
        self.definitions.update({e.id: e for e in (*rules, unit, phase, design)})
        root = self.service.store.read_context(AUTH)
        result = self.service.revise_authoring_project(AUTH, 'admin', ProjectRevision(
            project=self.project.ref, base_context=root.ref, design=design.ref,
            artifacts=(selected,), candidates=(artifact, *definitions, *rules, unit, phase, design),
            explanation='Simulated ' + kind + ' output; exact production project selection.'),
            request_id='project-stage-' + version)
        proposal = self.service.store.read(result.proposal, owner=AUTH)
        self.project = next(c for c in proposal_candidates(self.service.store, proposal) if c.ref == result.project)
        self.domain = next(c for c in proposal_candidates(self.service.store, proposal) if c.ref == result.domain)
        self.design = design
        return proposal

    def release(self, version='1', approve=False):
        """Propose through the production release command; approve only when asked."""
        result = self.service.propose_release(AUTH, 'admin', ReleaseCommand(project=self.project.ref,
            domain=self.domain.ref, base_context=self.service.store.read_context(AUTH).ref),
            request_id='release-' + version)
        proposal = self.service.store.read(result.proposal, owner=AUTH)
        release = next(c for c in proposal_candidates(self.service.store, proposal) if c.ref == result.release)
        if approve:
            self.review_and_apply(AUTH, proposal, 'release-' + version)
        return proposal, release


class ProductionAuthoring(SimulatedAuthoring):
    """Real generator services and typed dispatch; only model responses are synthetic."""

    def __init__(self, service):
        super().__init__(service)
        from tests.generator_fixtures import SyntheticModels
        self.models = SyntheticModels()
        self.activities = {}
        self.packages = {}

    def generate(self, kind, version='1'):
        from aimpro.generation_state import GeneratedArtifact
        from aimpro.generators import GenerationCommand
        view = self.service.inspect_authoring_project(AUTH, 'admin', 'synthetic-course')
        command = GenerationCommand(project=self.project.ref,
            base_context=self.service.store.read_context(AUTH).ref,
            assessments=tuple(a.resource for a in view.manifest.artifacts if a.kind == 'ASSESSMENT')
                if kind != 'ASSESSMENT' else (),
            requirements=('Explain two prompting choices.',) if version != '1' else ())
        method = {'ASSESSMENT': self.service.generate_project_assessments,
                  'TEACHER_CONTENT': self.service.generate_project_teacher,
                  'TRAINER_CONTENT': self.service.generate_project_trainer}[kind]
        result = method(AUTH, 'admin', command, request_id=kind + '-' + version,
                        authoring_factory=self.models.factory)
        assert result.kind == 'PROPOSAL', result
        proposal = self.service.store.read(result.proposal_refs[0], owner=AUTH)
        saved = proposal_candidates(self.service.store, proposal)
        self.project = next(c for c in saved if c.id == self.project.id)
        self.domain = next(c for c in saved if c.type == 'DomainModel')
        self.design = next(c for c in saved if c.type == 'LearningDesign')
        for candidate in saved:
            if candidate.type == 'Resource':
                try:
                    package = GeneratedArtifact.model_validate_json(candidate.fields['contentOrLocator'])
                except ValueError:
                    continue
                self.packages[kind] = package
                self.definitions[{'ASSESSMENT': 'course:assessment-artifact',
                    'TEACHER_CONTENT': 'course:teacher-artifact', 'TRAINER_CONTENT': 'course:trainer-artifact'}[kind]] = candidate
        alias = {'ASSESSMENT': 'course:assess', 'TEACHER_CONTENT': 'course:explain', 'TRAINER_CONTENT': 'course:practice'}[kind]
        self.activities[alias] = next(c for c in saved if c.type == 'ActivityDefinition')
        self.definitions.update({c.id: c for c in saved})
        return proposal

    def configure_completion(self, version='1'):
        """Propose and apply the completion rules with the production command (S09c2).

        Generators never infer completion rules, so a frozen release can only carry
        them through an explicit, reviewed revision of the composite design.
        """
        result = self.service.propose_completion_rules(AUTH, 'admin', CompletionRules(
            project=self.project.ref, base_context=self.service.store.read_context(AUTH).ref),
            request_id='completion-' + version)
        proposal = self.service.store.read(result.proposal, owner=AUTH)
        saved = proposal_candidates(self.service.store, proposal)
        self.review_and_apply(AUTH, proposal, 'completion-' + version)
        self.project = next(c for c in saved if c.ref == result.project)
        self.domain = next(c for c in saved if c.ref == result.domain)
        self.design = next(c for c in saved if c.ref == result.design)
        self.rules = [c for c in saved if c.type == 'RuleDefinition']
        return proposal

    def configure_help(self, helps, version='1'):
        """Propose and apply the help a learner may ask per activity (D45) with the production command.

        ``helps`` maps an activity intent to the helps on there; other activities keep the defaults.
        """
        from learning.projects import HelpChoice, LearnerHelp
        view = self.service.learner_help(AUTH, 'admin', 'synthetic-course')
        result = self.service.propose_learner_help(AUTH, 'admin', LearnerHelp(
            project=self.project.ref, base_context=self.service.store.read_context(AUTH).ref,
            activities=tuple(HelpChoice(activity=a.activity.id, helps=helps.get(a.intent, a.helps))
                             for a in view.activities)), request_id='help-' + version)
        proposal = self.service.store.read(result.proposal, owner=AUTH)
        saved = proposal_candidates(self.service.store, proposal)
        self.review_and_apply(AUTH, proposal, 'help-' + version)
        self.project = next(c for c in saved if c.ref == result.project)
        self.domain = next(c for c in saved if c.ref == result.domain)
        return proposal

    def selections(self, release, scope, omit=()):
        """Explicit bindings for every pinned requirement, read from the frozen closure."""
        view = self.service.inspect_release(AUTH, 'admin', release.ref)
        requirements = {r.id: r for r in view.closure if r.type == 'ResourceRequirement'}
        pins = {}
        for package in self.packages.values():
            for item in package.items:
                pins.update(item.materials)
        return tuple(BindingSelection(requirement=requirements[key], resource=resource, usage_scope=scope)
                     for key, resource in sorted(pins.items()) if key not in omit and key in requirements)

    def delivery_import(self, release, context_id=DELIVERY, request_id='import-1', scope=None,
                        omit=(), handlers=True, service=None):
        """Propose the production delivery import with explicit bindings and handlers."""
        service = service or self.service
        scope = scope or context_id + ':' + request_id
        view = self.service.inspect_release(AUTH, 'admin', release.ref)
        rules = [r for r in view.closure if r.type == 'RuleDefinition' and r.id.startswith('completion-rule:')]
        command = DeliveryImport(release=release.ref, authoring_context=AUTH,
            base_context=service.store.read_context(context_id).ref, scope_name=scope,
            bindings=self.selections(release, scope, omit),
            completion_handlers=tuple(RuleBinding(rule=r, handler='all_completed') for r in rules) if handlers else ())
        return service.propose_delivery_import(context_id, 'admin', command, request_id=request_id)


def evaluation_draft(evidence, *, criterion='clarity', level='clear', result=None):
    """A synthetic response of the runtime assessor for the seeded rubric (one criterion, ``clarity``)."""
    from learning.evaluation import EvaluationDraft
    return EvaluationDraft(judgments=({'criterion_key': criterion, 'level_key': level,
        'reason': 'The task, audience and tone are named.', 'evidence_refs': (evidence,)},),
        result=result or 'Synthetic draft: the response meets the clarity criterion.')


def synthetic_evaluation(prompt):
    """A synthetic runtime assessor for any rubric: the highest level of each criterion, on the evidence given."""
    from learning.evaluation import EvaluationDraft
    data = json.loads(prompt.split('\nDATA\n', 1)[1])
    evidence = data['evidence'][0]['ref']
    criteria = data['rubric']['criteria'] if data['rubric'] else []
    return EvaluationDraft(judgments=tuple({'criterion_key': c['key'], 'level_key': c['levels'][-1]['key'],
        'reason': 'Synthetic judgment: the response meets this level descriptor.', 'evidence_refs': (evidence,)}
        for c in criteria), result='Synthetic draft evaluation for the assessor to decide.')


class SyntheticAssessor:
    """The runtime assessor's model, answering with the given drafts in order; an exception is raised instead.

    ``prompts`` records every prompt; ``factory`` stands for the production builder, called once per request.
    """
    def __init__(self, *drafts):
        self.drafts, self.prompts = list(drafts), []

    def factory(self):
        return self.draft

    def draft(self, prompt):
        self.prompts.append(prompt)
        answer = self.drafts.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


class SimulatedRuntimeAgents:
    """Use the real Flow, authorization and worker guards with no model clients."""
    def __init__(self, service, authoring=None):
        self.service = service
        self.authoring = authoring
        self.events = []
        self.scopes = []

    def evaluation_candidate(self, context, evidence, request_id):
        activity = context.snapshot.get(evidence.fields['activity'])
        spec = context.snapshot.get(activity.fields['assessmentSpec'])
        return entity('Evaluation', 'evaluation:' + request_id, {
            'context': ref(context.snapshot.context), 'evidence': [ref(evidence)],
            'specification': ref(spec), 'mode': 'FORMATIVE', 'result': 'Synthetic criterion observation only.',
            'reviewPayloadKey': 'pending', 'criterionJudgments': [{
                'criterionKey': 'clarity', 'levelKey': 'clear', 'evidenceRefs': [ref(evidence)],
                'reason': 'The supplied fictional text names a task, audience and tone.'}]})

    def assessor_draft(self, evidence, request_id, mode='FORMATIVE'):
        """The production runtime assessor (S11) on an observed attempt, for an assessor; only the model is synthetic."""
        assessor = SyntheticAssessor(evaluation_draft(evidence.ref))
        result = self.service.propose_evaluation(DELIVERY, 'admin', {'evidence': evidence.ref, 'mode': mode},
                                                 request_id=request_id, assessor_factory=assessor.factory)
        assert result.kind == 'PROPOSAL', result
        self.events.append('learner-response-evaluator')
        return self.service.store.read(result.proposal_refs[0], owner=DELIVERY)

    def engine(self, request):
        import main  # Apply the repository's vendor-telemetry privacy configuration.
        from agent_system.config import LLMSettings, OrchestratorSettings, load_category_catalog, parse_agent_file
        from agent_system.orchestrator import Orchestrator
        from agent_system.plan import PlanStep, RetrievalRequest
        from agent_system.registry import AgentRegistry
        from agent_system.dispatch import TaskDispatcher
        context = self.service._context(DELIVERY, 'learner', request)
        role, name, kind = {
            'EXPLAIN': ('teacher', 'lesson-explainer', 'EXPLANATION'),
            'PRACTICE': ('trainer', 'guided-practice-coach', 'GUIDED_PRACTICE'),
            'ASSESS': ('evaluator', 'learner-response-evaluator', 'ASSESSMENT'),
        }[request.intent]
        activity = context.snapshot.get(request.activity_refs[0])
        outcome = EntityRef.model_validate(activity.fields['outcomes'][0])
        source = context.snapshot.get(EntityRef(type='Resource', id='wp3:test', version='v1'))
        citation = Citation(source=source.ref, supportedClaim='The synthetic example makes task, audience and tone explicit.')
        specialization = next(e for e in context.snapshot.active_domain()
                              if e.type == 'AgentSpecialization' and e.fields['registryName'] == name)
        capability = Capability(capability='search_documents', accessPath='ORCHESTRATOR_RETRIEVAL',
            operations=('read',), scope=specialization.fields['capabilities'][0]['scope'],
            purpose='Use exact approved resources for the synthetic activity.')
        plan = LearningPlanDraft(steps=(LearningStepDraft(
            step=PlanStep(id='step', agent=name, task='Address the supplied synthetic activity and evidence.',
                retrieval=RetrievalRequest(tool='search_documents', query='prompting', k=3)),
            specialization=specialization.ref,
            intent=request.intent, expected_output=kind, activities=(activity.ref,),
            coverage=(outcome,), required_capabilities=(capability,)),))
        events = self.events
        class Lead:
            def kickoff(self, prompt, response_format):
                if response_format is LearningPlanDraft:
                    result = plan
                elif response_format is SemanticReview:
                    result = SemanticReview(verdict='ACCEPT', reason='Simulated review, not a quality guarantee.')
                else:
                    result = LearningResponse(kind='ANSWER', content='Synthetic ' + role + ' response.',
                        citations=(citation,), coverage=(outcome,))
                return SimpleNamespace(pydantic=result)
        def worker(config, brief):
            events.append(config.name)
            data = json.loads(brief.split('\nTASK_DATA\n')[1])
            proposals = ()
            if role in {'trainer', 'evaluator'}:
                assert any(e['ref'] == request.references[0].model_dump() for e in data['activities_and_evidence'])
            if role == 'evaluator':
                spec = context.snapshot.get(activity.fields['assessmentSpec'])
                assert any(e['ref'] == spec.ref.model_dump() for e in data['activities_and_evidence'])
                evidence = context.snapshot.get(request.references[0])
                evaluation = self.evaluation_candidate(context, evidence, request.request_id)
                proposals = (ProposedChange(targets=(context.snapshot.context.ref,), candidates=(evaluation,),
                    explanation='Review the simulated formative judgment against the observed synthetic submission.'),)
            return WorkerOutput(kind=kind, content='Synthetic ' + role + ': identify task, audience and tone; explain your choices.',
                citations=(citation,), coverage=(outcome,), proposals=proposals)
        def search(query, k, *, scope):
            self.scopes.append(scope)
            assert scope.mode == 'LEARNING' and not scope.source_scope_keys and KEY in scope.resource_keys
            return corpus_response()
        registry = AgentRegistry.load(ROOT / 'agents', profiles={'openrouter', 'local'},
            tools={'search_documents': object()}, skills={p.name: object() for p in (ROOT / 'skills').iterdir() if p.is_dir()},
            settings=LLMSettings(temperature=.2, top_p=.9, timeout=600),
            categories=load_category_catalog(ROOT / 'categories'))
        return Orchestrator(lead_llm='simulated', registry=registry,
            dispatcher=TaskDispatcher(registry=registry, worker=worker, logger=logging.getLogger('architecture-test')),
            search=search, settings=OrchestratorSettings(max_steps=1), logger=logging.getLogger('architecture-test'),
            agent_factory=lambda **kwargs: Lead(), lead_config=parse_agent_file(ROOT / 'control/lead.md'), lead_skills=[])

    def request(self, activity_id, intent, request_id, evidence=None):
        if self.authoring:
            activity_id = self.authoring.activities[activity_id].id
        context = self.service._context(DELIVERY, 'learner')
        activity = next(e for e in context.snapshot.active_domain() if e.id == activity_id)
        request = LearningRequest(request_id=request_id, context_ref=context.snapshot.context.ref,
            subject_key='learner', text='Work with this synthetic fictional business prompt.', intent=intent,
            activity_refs=(activity.ref,), references=(evidence.ref,) if evidence else ())
        self.service.orchestrator_factory = lambda: self.engine(request)
        return request, self.service.request(request)
