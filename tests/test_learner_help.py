"""D45, S13c: the teacher chooses per activity the help a learner may ask, reviewed, released and honoured.

Production authoring, release, import and activation commands over a temporary store; the generators'
model responses are synthetic and no agent is built: a question for a help that is off is refused
before planning, so the service's orchestrator factory, which fails the test, is never called.
"""

import unittest
from unittest.mock import Mock

from agent_system.config import LLMSettings, load_category_catalog
from agent_system.registry import AgentRegistry
from learning.authoring import ProjectManifest
from learning.context import LearningRequest
from learning.decisions import proposal_candidates
from learning.help import HELP_OFF, HELP_PURPOSE, help_rule_id, read_condition
from learning.learner import course_view
from learning.metamodel import load_contract
from learning.planning import direct_plan
from learning.projects import HelpChoice, LearnerHelp
from learning.service import LearningService
from learning.store import StateConflict
from tests.authoring_cycle_fixtures import AUTH, DELIVERY, ROOT
from tests.store_backends import on_both_backends
from tests.test_releases import ReleaseTest


def runtime_registry():
    return AgentRegistry.load(ROOT / 'agents', profiles={'openrouter', 'local'},
        tools={'search_documents': object()}, skills={p.name: object() for p in (ROOT / 'skills').iterdir() if p.is_dir()},
        settings=LLMSettings(temperature=.2, top_p=.9, timeout=600), categories=load_category_catalog(ROOT / 'categories'))


@on_both_backends
class LearnerHelpTest(ReleaseTest):
    def choose(self, helps, request_id='help-1', apply=True):
        """Propose the teacher's helps (activity id → helps) for every activity, in course order, and apply it."""
        view = self.service.learner_help(AUTH, 'admin', 'synthetic-course')
        command = LearnerHelp(project=self.author.project.ref, base_context=self.store.read_context(AUTH).ref,
            activities=tuple(HelpChoice(activity=a.activity.id, helps=helps.get(a.activity.id, a.helps))
                             for a in view.activities))
        result = self.service.propose_learner_help(AUTH, 'admin', command, request_id=request_id)
        proposal = self.store.read(result.proposal, owner=AUTH)
        saved = proposal_candidates(self.store, proposal)
        if apply:
            self.author.review_and_apply(AUTH, proposal, request_id)
            self.author.project = next(c for c in saved if c.ref == result.project)
            self.author.domain = next(c for c in saved if c.ref == result.domain)
        return result, saved

    def test_defaults_then_the_teachers_choice_reviewed_with_the_design(self):
        self.build()
        view = self.service.learner_help(AUTH, 'admin', 'synthetic-course')
        self.assertIsNone(view.rule)
        by_intent = {a.intent: a for a in view.activities}
        self.assertEqual(set(by_intent), {'EXPLAIN', 'PRACTICE', 'ASSESS'})
        self.assertEqual(by_intent['ASSESS'].helps, ())
        self.assertEqual((by_intent['PRACTICE'].helps, by_intent['EXPLAIN'].helps),
                         (('SOCRATIC', 'TEACHER'), ('SOCRATIC', 'TEACHER')))
        self.assertTrue(all(a.helps == a.default_helps for a in view.activities))
        assess, practice = by_intent['ASSESS'].activity.id, by_intent['PRACTICE'].activity.id
        before = self.store.read_context(AUTH)
        result, saved = self.choose({assess: ('SOCRATIC',), practice: ('TEACHER',)}, apply=False)
        # A proposal: nothing changes until the teacher reviews and applies it; the content is unchanged.
        self.assertEqual(self.store.read_context(AUTH), before)
        [rule] = [c for c in saved if c.type == 'RuleDefinition']
        self.assertEqual((rule.id, rule.fields['purpose']), (help_rule_id(view.design.id), HELP_PURPOSE))
        self.assertEqual(read_condition(rule)[assess], ('SOCRATIC',))
        self.assertEqual({c.type for c in saved}, {'RuleDefinition', 'Resource', 'DomainModel', 'ExecutionContext'})
        domain = next(c for c in saved if c.type == 'DomainModel')
        self.assertIn(rule.ref.model_dump(), domain.fields['definitions'])
        project = next(c for c in saved if c.ref == result.project)
        self.assertEqual(ProjectManifest.model_validate_json(project.fields['contentOrLocator']).learner_help, rule.ref)
        self.author.review_and_apply(AUTH, self.store.read(result.proposal, owner=AUTH), 'help-1')
        self.author.project, self.author.domain = project, domain
        view = self.service.learner_help(AUTH, 'admin', 'synthetic-course')
        self.assertEqual(view.rule, rule.ref)
        chosen = {a.activity.id: a.helps for a in view.activities}
        self.assertEqual((chosen[assess], chosen[practice]), (('SOCRATIC',), ('TEACHER',)))
        # A later revision of the project keeps the choice.
        self.author.configure_completion('2')
        manifest = ProjectManifest.model_validate_json(self.author.project.fields['contentOrLocator'])
        self.assertEqual(manifest.learner_help, rule.ref)
        self.assertIn(rule.ref.model_dump(), self.author.domain.fields['definitions'])

    def test_the_choice_names_every_activity_once_in_course_order(self):
        self.build()
        view = self.service.learner_help(AUTH, 'admin', 'synthetic-course')
        base = self.store.read_context(AUTH).ref
        choices = tuple(HelpChoice(activity=a.activity.id, helps=a.helps) for a in view.activities)
        for wrong in (choices[:-1], choices[::-1], (*choices, choices[0]),
                      (*choices[:-1], HelpChoice(activity='course:unknown'))):
            with self.subTest(wrong=[c.activity for c in wrong]), self.assertRaisesRegex(ValueError, 'every activity'):
                self.service.propose_learner_help(AUTH, 'admin', LearnerHelp(
                    project=self.author.project.ref, base_context=base, activities=wrong),
                    request_id='help-' + str(len(wrong)) + wrong[0].activity)
        with self.assertRaises(ValueError):
            HelpChoice(activity='course:assess', helps=('TRAINER',))
        stale = self.store.read_context(AUTH).ref.model_copy(update={'version': 'stale'})
        with self.assertRaises(StateConflict):
            self.service.propose_learner_help(AUTH, 'admin', LearnerHelp(
                project=self.author.project.ref, base_context=stale, activities=choices), request_id='help-stale')

    def test_the_release_freezes_the_choice_and_the_runtime_honours_it(self):
        self.build()
        view = self.service.learner_help(AUTH, 'admin', 'synthetic-course')
        ids = {a.intent: a.activity.id for a in view.activities}
        _, saved = self.choose({ids['ASSESS']: ('SOCRATIC',), ids['PRACTICE']: ('TEACHER',), ids['EXPLAIN']: ()})
        [rule] = [c for c in saved if c.type == 'RuleDefinition']
        _, release = self.author.release(approve=True)
        self.assertIn(rule.ref, self.service.inspect_release(AUTH, 'admin', release.ref).closure)
        # A later choice in the authoring course does not reach the frozen release.
        self.choose({ids['ASSESS']: ()}, request_id='help-2')
        self.assertIn(rule.ref, self.service.inspect_release(AUTH, 'admin', release.ref).closure)
        result, delivery = self.imported(release)
        self.assertIn('reasoning-questioner', result.preview.workers)
        self.author.review_and_apply(DELIVERY, self.store.read(self.activation(delivery).proposal, owner=DELIVERY),
                                     'activate', service=delivery)
        context = delivery._context(DELIVERY, 'learner')
        shown = {}
        def walk(node):
            for activity in node.activities:
                shown[activity.ref.id] = activity.helps
            for child in node.children:
                walk(child)
        walk(course_view(context).structure)
        self.assertEqual(shown, {ids['ASSESS']: ('SOCRATIC',), ids['PRACTICE']: ('TEACHER',), ids['EXPLAIN']: ()})

        def ask(intent, activity_id, request_id):
            activity = next(e for e in context.snapshot.active_domain() if e.id == activity_id)
            request = LearningRequest(request_id=request_id, context_ref=context.snapshot.context.ref,
                subject_key='learner', text='How do I start?', intent=intent, problem_key=activity_id,
                activity_refs=(activity.ref,))
            return request, delivery.request(request)

        no_agents = Mock(side_effect=AssertionError('A help that is off must not build any agent'))
        delivery.orchestrator_factory = no_agents
        for intent, activity in (('EXPLAIN', ids['ASSESS']), ('SOCRATIC_GUIDANCE', ids['PRACTICE']),
                                 ('EXPLAIN', ids['EXPLAIN']), ('SOCRATIC_GUIDANCE', ids['EXPLAIN'])):
            with self.subTest(intent=intent, activity=activity):
                request, response = ask(intent, activity, 'off-' + intent + activity)
                self.assertEqual((response.kind, response.content), ('FAILURE', HELP_OFF))
                self.assertEqual([f.code for f in response.findings], ['HELP_OFF'])
                self.assertIsNone(self.store.request_result(request.request_id, DELIVERY,
                                  __import__('learning.store', fromlist=['canonical']).canonical(
                                      request.model_dump(mode='json'))))
        no_agents.assert_not_called()
        # A help that is on is planned from the activity's page with the delivery's own workers (D39, #161).
        for intent, activity, worker in (('SOCRATIC_GUIDANCE', ids['ASSESS'], 'reasoning-questioner'),
                                         ('EXPLAIN', ids['PRACTICE'], 'lesson-explainer')):
            with self.subTest(intent=intent, activity=activity):
                found = next(e for e in context.snapshot.active_domain() if e.id == activity)
                request = LearningRequest(request_id='on-' + intent, context_ref=context.snapshot.context.ref,
                    subject_key='learner', text='How do I start?', intent=intent, problem_key=activity,
                    activity_refs=(found.ref,))
                [task] = direct_plan(delivery._context(DELIVERY, 'learner', request), runtime_registry())
                self.assertEqual(task.step.agent, worker)
                self.assertEqual(task.record.fields['activities'], [found.ref.model_dump()])


if __name__ == '__main__':
    unittest.main()
