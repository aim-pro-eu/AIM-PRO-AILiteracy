from __future__ import annotations

import json
import logging
from uuid import uuid4

from learning.assessment import record_attempt
from learning.context import LearningRequest, RunContext, load_context
from learning.contracts import EntityRef, Finding, entity_data, make_entity
from learning.decisions import create_proposal, save_proposal, record_decision, apply_proposal
from learning.metamodel import validate_entity
from learning.outputs import LearningResponse
from learning.planning import LegacyAgentReferenceError
from learning.policies import authorize
from learning.store import StateConflict, canonical
from learning.validation import validate_snapshot, check_readiness


ABANDONED_CONTENT = 'Request abandoned by an administrator.'
# What a run of the learning agents records besides proposals; never an Evaluation or a learner's state (S12).
RUN_RECORDS = frozenset({'TaskPlan', 'WorkerTask', 'TaskResult'})


class LearningService:
    def __init__(self, store, contract, policy, orchestrator_factory, policies=None):
        """``policies`` finds the installed trusted policy of another context by its exact reference, or ``None``.

        Only a delivery import reads another context, the authoring one, with that context's own policy.
        """
        self.store, self.contract, self.policy = store, contract, policy
        self.orchestrator_factory, self.policies = orchestrator_factory, policies

    def policy_for(self, context_id, subject_key):
        """The installed policy as it applies to the subject in the context: with the context's learner grant for a
        participant who is only a learner there (D37, S12b); otherwise the installed policy itself."""
        from learning.enrolment import learner_policy
        return learner_policy(self.store, self.policy, context_id, subject_key)

    def _context(self, context_id, subject_key, request=None):
        root = self.store.read_context(context_id)
        request = request or LearningRequest(request_id=uuid4().hex, context_ref=root.ref,
                                             subject_key=subject_key, text='Local operation', intent='STATE')
        policy = self.policy_for(context_id, subject_key)
        snapshot = load_context(self.store, request, policy, self.contract)
        participant = next(snapshot.get(ref) for ref in root.fields['participants']
                           if snapshot.get(ref).fields['subjectKey'] == subject_key)
        return RunContext(snapshot, policy, self.contract, request, participant, policies=self.policies)

    def bootstrap(self, context_id, subject_key):
        ref = EntityRef(type='ExecutionContext', id=context_id, version='1')
        authorize(self.policy, subject_key, 'bootstrap', ref)
        if 'ADMINISTRATOR' not in self.policy.subjects[subject_key].roles:
            raise ValueError('Bootstrap requires administrative authority')
        if self.store.has_context(context_id):
            raise ValueError('Context already exists')
        policy = make_entity('PolicySet', self.policy.policy_ref.id, {
            'sourceScopes': sorted(self.policy.scopes) or ['No external source authorized'], 'approvalConditions':['Decision by the authorized responsible person'],
            'permissions':['Trusted local configuration; generated text grants no authority']},
            version=self.policy.policy_ref.version, responsible=subject_key)
        try:
            policy = self.store.read(policy.ref, owner=context_id)
        except ValueError:
            pass
        participants = [make_entity('Participant', f'{context_id}:participant:{subject}', {
            'subjectKey':subject, 'roles':grant.roles, 'learningNeeds':[]}, origin='INITIAL_CONTEXT', responsible=subject_key)
            for subject, grant in self.policy.subjects.items() if 'read' in grant.actions.get(context_id, [])]
        if not any(p.fields['subjectKey'] == subject_key for p in participants):
            raise ValueError('Bootstrap administrator needs read permission')
        root = make_entity('ExecutionContext',context_id, {
            'metamodelVersion':self.contract.version,'models':[], 'mode':'PREPARATION','status':'DRAFT',
            'participants':[p.ref.model_dump() for p in participants], 'policies':policy.ref.model_dump(),
            'resourceBindings':[], 'learningStates':[], 'activityOccurrences':[]}, origin='INITIAL_CONTEXT', responsible=subject_key)
        root = validate_entity(entity_data(root), self.contract)
        self.store.seed((policy,*participants,root), owner=context_id)
        return root

    def propose(self, context_id, subject_key, targets, candidates, explanation):
        from learning.releases import refuse_generic
        context = self._context(context_id, subject_key)
        refuse_generic(context, candidates)
        proposal = create_proposal(context, targets, candidates, explanation)
        save_proposal(self.store, context, proposal, candidates)
        return proposal

    def decide(self, context_id, subject_key, target, decision, reason, *, expected_key=None):
        # The checks and the writes share one write transaction: what was checked is what is decided.
        with self.store.write_transaction():
            return record_decision(self.store, self._context(context_id, subject_key), target, decision, reason,
                                   expected_key=expected_key)

    def apply(self, context_id, subject_key, proposal, operation_id):
        return apply_proposal(self.store, self._context(context_id, subject_key), proposal, operation_id=operation_id)

    def authorize_jobs(self, context_id, subject_key):
        """Check that the subject may queue and follow agent jobs here: ``propose``, as each generator checks."""
        authorize(self.policy_for(context_id, subject_key), subject_key, 'propose', self.store.read_context(context_id).ref)
        self._context(context_id, subject_key)

    def authorize_abandonment(self, context_id, subject_key):
        """Check the administrative authority that :meth:`abandon_request` requires; records nothing."""
        authorize(self.policy_for(context_id, subject_key), subject_key, 'apply', self.store.read_context(context_id).ref)
        context = self._context(context_id, subject_key)
        roles = set(context.policy.subjects[subject_key].roles) & set(context.participant.fields['roles'])
        if 'ADMINISTRATOR' not in roles:
            raise ValueError('Abandonment requires administrative authority')

    def abandon_request(self, context_id, subject_key, request_id):
        self.authorize_abandonment(context_id, subject_key)
        response = LearningResponse(kind='FAILURE', content=ABANDONED_CONTENT)
        self.store.abandon_request(request_id, context_id, response.model_dump(mode='json'))
        return response

    def submit(self, context_id, subject_key, activity, content, request_id):
        return record_attempt(self.store, self._context(context_id, subject_key), activity, content, request_id=request_id)

    def submit_attempt(self, context_id, subject_key, activity, content, *, request_id):
        """A learner's attempt through the Learner API (S12), under the learner's own request id."""
        from learning.learner import submit_attempt
        return submit_attempt(self.store, self._context(context_id, subject_key), activity, content, request_id)

    def authorize_learner_requests(self, context_id, subject_key):
        """Check that the subject may ask questions here as a learner of an active course; records nothing."""
        from learning.learner import learner_context
        context = learner_context(self._context(context_id, subject_key))
        authorize(context.policy, subject_key, 'interact', context.snapshot.context.ref)

    def ask(self, context_id, subject_key, question, *, request_id, orchestrator_factory):
        """A learner's question, run as :meth:`request` with ``orchestrator_factory`` (the learner request job, S12)."""
        from learning.learner import question_request
        request = question_request(self._context(context_id, subject_key), question, request_id)
        return self.request(request, orchestrator_factory=orchestrator_factory)

    def learner_answer(self, context_id, subject_key, request_id):
        """The recorded response to the learner's own question under ``request_id``, or ``None``."""
        from learning.learner import own_answer
        with self.store.read_transaction():
            return own_answer(self.store, self._context(context_id, subject_key), request_id)

    def generate_aimpro(self, context_id, subject_key, project, *, request_id, lead_factory,
                        scenario='SCN01', competencies='elena_usecase_competencies', root_id=None,
                        source_scope=None, query=None, k=5, search_factory=None):
        from aimpro.lead import prepare_input
        from aimpro.didactic import generate
        from aimpro.execution import candidates as map_candidates

        context = self._context(context_id, subject_key)
        authorize(self.policy, subject_key, 'propose', context.snapshot.context.ref)
        if source_scope is not None:
            from learning.policies import scope_allows
            if (not scope_allows(self.policy, source_scope, context_id, subject_key) or
                    source_scope not in self.policy.scopes[source_scope].sources):
                raise ValueError('Corpus source scope is not authorized')
            if (not isinstance(query, str) or not query.strip() or type(k) is not int or
                    not 1 <= k <= 20 or search_factory is None):
                raise ValueError('Corpus retrieval requires a query, valid limit and search factory')
        elif query is not None:
            raise ValueError('Corpus retrieval requires an explicit authorized source scope')
        # Validate the request identity before reading source data or invoking a model.
        LearningRequest(request_id=request_id, context_ref=context.snapshot.context.ref,
                        subject_key=subject_key, text='Generate AIM-PRO teaching draft', intent='STATE')
        data = prepare_input(project, scenario=scenario, competencies=competencies, root_id=root_id)
        payload = canonical({'operation': 'AIMPRO_GENERATE', 'subject_key': subject_key, 'intent': 'STATE',
            'source_sha256': data.source.source_sha256, 'root_id': data.source.root_id,
            'metamodel_fingerprint': data.metamodel_fingerprint})
        if source_scope is not None:
            payload = canonical({'authoring': json.loads(payload), 'source_scope': source_scope,
                                 'query': query.strip(), 'k': k})
        cached = self.store.request_result(request_id, context_id, payload)
        if cached is not None:
            return LearningResponse.model_validate(cached)
        root = context.snapshot.context
        if (root.fields['mode'], root.fields['status']) != ('PREPARATION', 'DRAFT'):
            raise ValueError('Didactic generation requires a PREPARATION DRAFT context')
        cached = self.store.claim_request(request_id, context_id, payload)
        if cached is not None:
            return LearningResponse.model_validate(cached)
        try:
            if source_scope is not None:
                from document_search.contracts import SearchScope
                from aimpro.retrieval import evidence_from_response
                result = search_factory()(query.strip(), k,
                    scope=SearchScope(mode='PREPARATION', source_scope_keys=(source_scope,)))
                evidence = evidence_from_response(query.strip(), source_scope, k, result)
                if not evidence.resources:
                    raise ValueError('No corpus evidence returned; grounded generation cannot proceed')
                data = data.model_copy(update={'corpus_evidence': evidence})
            lead, budget = lead_factory()
            draft = generate(data, lead=lead, max_context_chars=budget)
            candidates = map_candidates(data, draft, context)
            explanation = 'Import a generated teaching draft into local ALM configuration only. ' + canonical({
                'source_sha256': data.source.source_sha256, 'metamodel_fingerprint': data.metamodel_fingerprint,
                'source_diagnostics': data.source.diagnostics, 'contract_findings': data.findings,
                'remaining_work': ['Review source gaps and generated materials', 'Select and approve required resources',
                                   'Define progression and assessment rules before activation']})
            proposal = create_proposal(context, (root.ref,), candidates, explanation)
            response = LearningResponse(kind='PROPOSAL', content='Teaching draft awaits human review; no learning execution or progress is assigned.',
                proposal_refs=(proposal.ref,), application_status='pending')
            with self.store.write_transaction():
                if self.store.read_context(context_id).version != root.version:
                    raise StateConflict('Context changed during didactic generation')
                save_proposal(self.store, context, proposal, candidates)
                self.store.finish_request(request_id, context_id, response.model_dump(mode='json'))
            return response
        except Exception:
            response = LearningResponse(kind='FAILURE', content='Teaching generation did not complete; no proposal was applied.')
        try:
            self.store.finish_request(request_id, context_id, response.model_dump(mode='json'))
        except StateConflict:
            return LearningResponse.model_validate(self.store.claim_request(request_id, context_id, payload))
        return response

    def propose_aimpro_bindings(self, context_id, subject_key, teaching_proposal, selections):
        from aimpro.bindings import propose_bindings
        return propose_bindings(self.store, self._context(context_id, subject_key), teaching_proposal, selections)

    def generate_aimpro_syllabus(self, context_id, subject_key, project, **kwargs):
        from aimpro.syllabus_service import generate_syllabus
        return generate_syllabus(self, context_id, subject_key, project, **kwargs)

    def prepare_aimpro_syllabus_sources(self, context_id, subject_key, project, plan, **kwargs):
        from aimpro.source_service import prepare_sources
        return prepare_sources(self, context_id, subject_key, project, plan, **kwargs)

    def discover_aimpro_syllabus_sources(self, context_id, subject_key, discovery, **kwargs):
        from aimpro.source_service import discover_sources
        return discover_sources(self, context_id, subject_key, discovery, **kwargs)

    def aimpro_source_request(self, context_id, subject_key, request_id, kind):
        """The subject's completed ``SOURCE_DISCOVERY`` or ``SOURCE_PREPARATION`` under the request id, or ``None``."""
        from aimpro.source_service import source_request
        return source_request(self, context_id, subject_key, request_id, kind)

    def aimpro_syllabus_request(self, context_id, subject_key, request_id):
        """The subject's ended Curator syllabus request under the request id, with every attempt, or ``None``."""
        from aimpro.syllabus_service import syllabus_request
        return syllabus_request(self, context_id, subject_key, request_id)

    def revise_aimpro_syllabus(self, context_id, subject_key, proposal, **kwargs):
        from aimpro.syllabus_refinement import revise_syllabus
        return revise_syllabus(self, context_id, subject_key, proposal=proposal, **kwargs)

    def edit_aimpro_syllabus(self, context_id, subject_key, proposal, draft, *, request_id):
        from aimpro.syllabus_refinement import edit_syllabus
        return edit_syllabus(self, context_id, subject_key, request_id=request_id, proposal=proposal, draft=draft)

    def aimpro_syllabus_proposal(self, context_id, subject_key, proposal_id):
        """The syllabus of a proposal, the proposal it refines and the course's applied syllabus, to compare.

        Returns ``(proposed, refined, current, design)``, each syllabus a ``ProposedSyllabus``: ``refined``
        and ``current`` (the proposal that applied the course's syllabus) may be ``None``; ``design`` is
        ``'NONE'``, ``'SYLLABUS'`` or ``'OTHER'`` (a course design that is not a Curator syllabus).
        A learner-only subject reads no proposal, as in :meth:`show`.
        """
        from aimpro.syllabus_state import proposed, resolve
        from learning.policies import AuthorizationError
        with self.store.read_transaction():
            context = self._context(context_id, subject_key)
            if self._learner_only(context):
                raise AuthorizationError('Action is not authorized')
            found = proposed(self.store, context, proposal_id)
            refines = found.artifact.revises
            refined = None if refines is None else proposed(self.store, context, refines.id)
            design = context.snapshot.context.fields.get('learningDesign')
            current = None
            if design is not None:
                try:
                    current = proposed(self.store, context, resolve(self.store, context, design).proposal.id)
                except ValueError:
                    pass
            return found, refined, current, 'NONE' if design is None else 'SYLLABUS' if current else 'OTHER'

    def propose_teacher_syllabus(self, context_id, subject_key, draft, *, request_id, revises=None):
        """The teacher's own course structure as a proposal by that teacher (S16); no model."""
        from learning.teacher_syllabus import propose_syllabus
        return propose_syllabus(self, context_id, subject_key, request_id=request_id, draft=draft, revises=revises)

    def teacher_syllabus_proposal(self, context_id, subject_key, proposal_id):
        """``(proposed, refined, current, design)`` of a teacher syllabus proposal, as
        :meth:`aimpro_syllabus_proposal` for the Curator's; a learner-only subject reads no proposal."""
        from learning.policies import AuthorizationError
        from learning.teacher_syllabus import proposal_view
        with self.store.read_transaction():
            context = self._context(context_id, subject_key)
            if self._learner_only(context):
                raise AuthorizationError('Action is not authorized')
            return proposal_view(self.store, context, proposal_id)

    def approved_aimpro_syllabus(self, context_id, subject_key, design):
        from aimpro.syllabus_state import resolve
        with self.store.read_transaction():
            context = self._context(context_id, subject_key)
            authorize(self.policy, subject_key, 'propose', context.snapshot.context.ref)
            return resolve(self.store, context, design)

    def initialize_authoring_project(self, context_id, subject_key, command, *, request_id):
        from learning.projects import ProjectInitialization, propose_project
        return propose_project(self, context_id, subject_key,
            ProjectInitialization.model_validate(command), request_id)

    def revise_authoring_project(self, context_id, subject_key, command, *, request_id):
        from learning.projects import ProjectRevision, propose_project
        return propose_project(self, context_id, subject_key,
            ProjectRevision.model_validate(command), request_id)

    def propose_completion_rules(self, context_id, subject_key, command, *, request_id):
        from learning.projects import CompletionRules, propose_project
        return propose_project(self, context_id, subject_key,
            CompletionRules.model_validate(command), request_id)

    def propose_learner_help(self, context_id, subject_key, command, *, request_id):
        from learning.projects import LearnerHelp, propose_project
        return propose_project(self, context_id, subject_key, LearnerHelp.model_validate(command), request_id)

    def learner_help(self, context_id, subject_key, project_id):
        from learning.projects import learner_help_view
        return learner_help_view(self, context_id, subject_key, project_id)

    def inspect_authoring_project(self, context_id, subject_key, project_id):
        from learning.projects import inspect_project
        return inspect_project(self, context_id, subject_key, project_id)

    def approved_project_syllabus(self, context_id, subject_key, project):
        from learning.projects import approved_project_syllabus
        return approved_project_syllabus(self, context_id, subject_key, project)

    def propose_release(self, context_id, subject_key, command, *, request_id):
        from learning.releases import propose_release
        return propose_release(self, context_id, subject_key, command, request_id)

    def inspect_release(self, context_id, subject_key, release):
        from learning.releases import inspect_release
        return inspect_release(self, context_id, subject_key, release)

    def propose_delivery_import(self, context_id, subject_key, command, *, request_id):
        from learning.releases import propose_delivery_import
        return propose_delivery_import(self, context_id, subject_key, command, request_id)

    def propose_activation(self, context_id, subject_key, command, *, request_id):
        from learning.releases import propose_activation
        return propose_activation(self, context_id, subject_key, command, request_id)

    def propose_membership(self, context_id, subject_key, command, *, request_id, install=None):
        """Propose a new member (D25); ``install`` writes the new trusted policy version before the proposal."""
        from learning.membership import propose_membership
        return propose_membership(self, context_id, subject_key, command, request_id, install)

    def propose_evaluation(self, context_id, subject_key, command, *, request_id, assessor_factory):
        """An assessor's evaluation draft on one observed attempt (S11); ``assessor_factory`` builds the model."""
        from learning.evaluation import propose_evaluation
        return propose_evaluation(self, context_id, subject_key, command, request_id, assessor_factory)

    def authorize_evaluation(self, context_id, subject_key):
        """Check that the subject may start evaluation drafts here: ``propose`` and ``ASSESSOR``; records nothing."""
        from learning.evaluation import authorize_assessor
        authorize_assessor(self._context(context_id, subject_key))

    def propose_enrolment(self, context_id, subject_key, command, *, request_id, install=None):
        """Open a delivery to learners (D37); ``install`` writes the new trusted policy version before the proposal."""
        from learning.membership import propose_enrolment
        return propose_enrolment(self, context_id, subject_key, command, request_id, install)

    def enrolment(self, context_id, subject_key, *, secret):
        """Whether the course is open to learners and its current code, derived with the host ``secret``."""
        from learning.membership import enrolment_view
        with self.store.read_transaction():
            return enrolment_view(self, context_id, subject_key, secret=secret)

    def reset_enrolment_code(self, context_id, subject_key, *, secret):
        from learning.membership import reset_enrolment_code
        return reset_enrolment_code(self, context_id, subject_key, secret=secret)

    def disable_enrolment_code(self, context_id, subject_key, *, secret):
        from learning.membership import disable_enrolment_code
        return disable_enrolment_code(self, context_id, subject_key, secret=secret)

    def add_learners(self, context_id, subject_key, command, *, request_id):
        """Add students to a course open to learners at once (D37, S12b); the course's members."""
        from learning.membership import add_learners
        return add_learners(self, context_id, subject_key, command, request_id)

    def members(self, context_id, subject_key):
        from learning.membership import course_members
        return course_members(self, context_id, subject_key)

    def course_view(self, context_id, subject_key):
        """The validated course of an active delivery as its learner sees it (D20, S12)."""
        from learning.learner import course_view
        with self.store.read_transaction():
            return course_view(self._context(context_id, subject_key))

    def own_progress(self, context_id, subject_key):
        """The learner's own occurrences, evidence, applied evaluations and learning states (S12)."""
        from learning.learner import own_progress
        with self.store.read_transaction():
            return own_progress(self.store, self._context(context_id, subject_key))

    def generate_project_assessments(self, context_id, subject_key, command, **kwargs):
        from learning.generation import generate_project
        return generate_project(self, context_id, subject_key, 'ASSESSMENT', command, **kwargs)

    def generate_project_teacher(self, context_id, subject_key, command, **kwargs):
        from learning.generation import generate_project
        return generate_project(self, context_id, subject_key, 'TEACHER_CONTENT', command, **kwargs)

    def generate_project_trainer(self, context_id, subject_key, command, **kwargs):
        from learning.generation import generate_project
        return generate_project(self, context_id, subject_key, 'TRAINER_CONTENT', command, **kwargs)

    def project_generation_request(self, context_id, subject_key, request_id):
        """The subject's ended Evaluator, Teacher or Trainer request under the request id, with every attempt, or ``None``."""
        from learning.generation import generation_request
        return generation_request(self, context_id, subject_key, request_id)

    def prepare_aimpro_execution(self, context_id, subject_key, *, learner, scope_name=None):
        from aimpro.execution_setup import prepare_execution
        return prepare_execution(self.store, self._context(context_id, subject_key),
                                 learner=learner, scope_name=scope_name)

    def export_aimpro_trace(self, context_id, subject_key, project, *, scenario='SCN01',
                            competencies='elena_usecase_competencies'):
        from aimpro.trace import export_trace
        # Keep root, history and candidate reads in one SQLite snapshot.
        with self.store.read_transaction():
            context = self._context(context_id, subject_key)
            return export_trace(self.store, context, project, scenario=scenario,
                                competencies=competencies)

    @staticmethod
    def _learner_only(context):
        return set(context.policy.subjects[context.request.subject_key].roles) <= {'LEARNER'}

    def pending_proposals(self, context_id, subject_key):
        """Proposals awaiting a decision; a learner-only subject sees none, as in :meth:`show`."""
        from learning.review import pending_proposals
        with self.store.read_transaction():
            context = self._context(context_id, subject_key)
            if self._learner_only(context):
                return ()
            return pending_proposals(self.store, context)

    def proposal_review(self, context_id, subject_key, proposal_id):
        """One proposal with its candidates, whatever its status; ``None`` for a learner-only subject, as above."""
        from learning.review import proposal_review
        with self.store.read_transaction():
            context = self._context(context_id, subject_key)
            if self._learner_only(context):
                return None
            return proposal_review(self.store, context, proposal_id)

    def show(self, context_id, subject_key):
        """The context, the entities the subject may see and the snapshot findings.

        A learner-only subject sees the context as it is now, its own participant record and its own learning
        records; the context lists only its own participant, occurrences and states, never another learner's (S12).
        """
        context = self._context(context_id, subject_key)
        learner_only = self._learner_only(context)
        root = context.snapshot.context
        if learner_only:
            root = root.model_copy(update={'fields': {**root.fields,
                'participants': [context.participant.ref.model_dump()],
                **{key: [ref for ref in root.fields[key] if EntityRef.model_validate(ref) in context.snapshot.entities]
                   for key in ('activityOccurrences', 'learningStates')}}})
        visible = []
        for entity in context.snapshot.entities.values():
            # Earlier revisions of the context, reachable from the learner's own records, list other learners.
            if learner_only and (entity.type not in {'ExecutionContext','Participant','LearningState','ActivityOccurrence','LearningEvidence'}
                    or entity.type == 'Participant' and entity.ref != context.participant.ref
                    or entity.type == 'ExecutionContext' and entity.ref != root.ref):
                continue
            visible.append(entity_data(root if entity.ref == root.ref else entity))
        if not learner_only:
            known = {(e['type'],e['id'],e['version']) for e in visible}
            for kind in ('ChangeProposal','HumanDecision','StateChange'):
                visible.extend(entity_data(e) for e in self.store.owned(context_id,kind)
                               if (e.type,e.id,e.version) not in known)
        return {'context':entity_data(root), 'entities':visible,
                'findings':[f.model_dump() for f in context.snapshot.findings]}

    def request(self, request, *, orchestrator_factory=None):
        """Run the request with the learning agents; ``orchestrator_factory`` replaces the service's own.

        Only the run's own records (:data:`RUN_RECORDS`) and its proposals are written; a run handing back any
        other record fails and writes nothing but its failure.
        """
        context = self._context(request.context_ref.id, request.subject_key, request)
        authorize(context.policy, request.subject_key, 'interact', request.context_ref)
        payload = canonical(request.model_dump(mode='json'))
        cached = self.store.request_result(request.request_id, request.context_ref.id, payload)
        if cached is not None and cached.get('kind') == 'FAILURE' and cached.get('content') == ABANDONED_CONTENT:
            return LearningResponse.model_validate(cached)
        findings = validate_snapshot(context.snapshot)
        for activity in (*request.activity_refs, *(r for r in request.references if r.type == 'ActivityDefinition')):
            findings += check_readiness(context.snapshot, activity, 'interact', learner_ref=context.participant.ref,
                                        policy=context.policy, subject_key=request.subject_key)
        if any(f.severity == 'BLOCKING' for f in findings):
            return LearningResponse(kind='CLARIFICATION', content='The context requires corrections before delegation.', findings=findings)
        if context.snapshot.context.fields['status'] not in {'DRAFT','ACTIVE'}:
            return LearningResponse(kind='CLARIFICATION', content='The context does not allow new activities.')
        # D45: a help the teacher has not turned on for the activity is refused before planning, with no model call.
        from learning.help import HELP_OFF, refused_help
        refused = refused_help(context.snapshot, request)
        if refused is not None:
            return LearningResponse(kind='FAILURE', content=HELP_OFF, findings=(Finding(code='HELP_OFF',
                target=refused.id, reason=HELP_OFF, resolution='Ask from an activity that offers this help.'),))
        if request.intent == 'SOCRATIC_GUIDANCE' and not request.problem_key:
            return LearningResponse(kind='CLARIFICATION',content='Identify the problem to maintain Socratic continuity.')
        if request.intent not in {'SOCRATIC_GUIDANCE','STATE','CLARIFICATION'} and not request.switch_from_socratic:
            rows = self.store.requests(request.context_ref.id)
            previous = None
            resolved_keys = set()
            for row in rows:
                value = json.loads(row.payload)
                if value.get('subject_key') != request.subject_key or value.get('intent') in {'STATE','CLARIFICATION'}:
                    continue
                key = value.get('problem_key')
                if (request.problem_key and key != request.problem_key) or key in resolved_keys:
                    continue
                result = json.loads(row.result) if row.result else {}
                if value.get('intent') == 'SOCRATIC_GUIDANCE':
                    previous = value
                    break
                if result.get('kind') in {'ANSWER','PARTIAL_RESULT','PROPOSAL'}:
                    resolved_keys.add(key)
                    if request.problem_key:
                        break
            if previous and previous.get('intent') == 'SOCRATIC_GUIDANCE':
                return LearningResponse(kind='CLARIFICATION',content='The problem remains in Socratic mode; switching requires an explicit choice.')
        if not any(e.type == 'AgentSpecialization' for e in context.snapshot.active_domain()):
            return LearningResponse(kind='CLARIFICATION', content='No authorized specialization is available. Propose the required model first.')
        cached = self.store.claim_request(request.request_id, request.context_ref.id, payload)
        if cached is not None:
            return LearningResponse.model_validate(cached)
        orchestrator = None
        try:
            orchestrator = (orchestrator_factory or self.orchestrator_factory)()
            response = orchestrator.run(request, context=context)
            if any(record.type not in RUN_RECORDS for record in orchestrator.last_records):
                raise ValueError('A run records only its plan, tasks and results')
            proposals = []
            for task_ref, proposed in (orchestrator.last_proposals if response.kind != 'FAILURE' else ()):
                candidates = tuple(candidate.model_copy(update={'provenance':candidate.provenance.model_copy(update={
                    'origin':'GENERATED_PROPOSAL', 'responsible':'worker',
                    'sources':[*candidate.provenance.sources,canonical(task_ref.model_dump())]})})
                    for candidate in proposed.candidates)
                proposal = create_proposal(context, proposed.targets, candidates, proposed.explanation)
                proposals.append((proposal, candidates))
            if proposals:
                response = response.model_copy(update={'kind':'PROPOSAL',
                    'proposal_refs':tuple(proposal.ref for proposal, _ in proposals),'application_status':'pending'})
            with self.store.write_transaction():
                for record in orchestrator.last_records:
                    self.store._put(record, request.context_ref.id)
                for proposal, candidates in proposals:
                    save_proposal(self.store, context, proposal, candidates)
                self.store.finish_request(request.request_id, request.context_ref.id, response.model_dump(mode='json'))
            return response
        except LegacyAgentReferenceError as error:
            response = LearningResponse(kind='CLARIFICATION', content=(
                f"Obsolete registryName: {error.name}. The specialization requires explicit migration "
                "through a proposal, review and authorized application."))
        except Exception:
            response = LearningResponse(kind='FAILURE', content='Execution did not complete. No proposal application is claimed.')
        finally:
            if orchestrator is not None and callable(close := getattr(orchestrator,'close',None)):
                try:
                    close()
                except Exception as error:
                    logging.getLogger('agent_system').warning('Orchestrator cleanup failed (%s)',type(error).__name__)
        try:
            self.store.finish_request(request.request_id, request.context_ref.id, response.model_dump(mode='json'))
        except StateConflict:
            return LearningResponse.model_validate(self.store.claim_request(request.request_id, request.context_ref.id, payload))
        return response
