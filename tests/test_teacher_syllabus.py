"""S16: the teacher's own course structure, without an AIM-PRO export (D40 option A). No model, no network."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from learning.contracts import EntityRef
from learning.metamodel import load_contract
from learning.policies import AuthorizationError
from learning.projects import TEACHER_LED_GENERATORS, ProjectInitialization, ProjectRevision, _teacher_selection
from learning.releases import ReleaseCommand
from learning.service import LearningService
from learning.store import LearningStore
from learning.teacher_syllabus import (
    LESSONS, NoTeacherSyllabus, TeacherLesson, TeacherSyllabusDraft, TeacherSyllabusError, checked, compare, parse_outline,
    proposed, required_kinds)
from tests.authoring_cycle_fixtures import AUTH, DELIVERY, trusted_policy
from tests.store_backends import block_network, new_store_location, on_both_backends


EXAMPLES = Path(__file__).resolve().parents[1] / 'examples' / 'teacher-led'


def outline(course):
    return (EXAMPLES / course / 'outline.md').read_text(encoding='utf-8')


def lesson(key, title='Title', purpose='Purpose', intents=('EXPLAIN',), outcomes=('Outcome',)):
    return {'key': key, 'title': title, 'purpose': purpose, 'planned_intents': list(intents),
            'outcomes': list(outcomes)}


def structure(*phases, title='Course', audience='Students'):
    return TeacherSyllabusDraft.model_validate({'title': title, 'audience': audience, 'phases': [
        {'title': name, 'lessons': list(lessons)} for name, lessons in phases]})


def statuses(comparison):
    return [(row.status, row.key) for row in comparison.lessons]


class OutlineTest(unittest.TestCase):
    def test_the_two_synthetic_courses_are_read_without_a_model(self):
        biology = parse_outline(outline('biology'))
        self.assertEqual(biology.title, 'Cell biology for first-year students')
        self.assertTrue(biology.audience.startswith('first-year undergraduate students'))
        self.assertEqual(biology.language, 'en')
        self.assertIn('introduction to the cell', biology.description)
        self.assertEqual([p.title for p in biology.phases],
                         ['The cell and its parts', 'Information and energy in the cell'])
        self.assertEqual([l.key for l in biology.lessons()], ['lesson-1', 'lesson-2', 'lesson-3', 'lesson-4',
                                                              'lesson-5'])
        self.assertEqual(sum(len(l.outcomes) for l in biology.lessons()), 12)
        third = biology.lessons()[2]
        self.assertEqual(third.title, 'DNA, transcription and translation')
        self.assertEqual(third.purpose, 'Students follow the path from a gene to a protein.')
        self.assertEqual(third.planned_intents, ('EXPLAIN', 'PRACTICE', 'ASSESS'))
        self.assertEqual(third.outcomes[2], 'Use the genetic code table to translate a short mRNA sequence.')
        software = parse_outline(outline('software-engineering'))
        self.assertEqual((len(software.phases), len(software.lessons()),
                          sum(len(l.outcomes) for l in software.lessons())), (2, 5, 10))

    def test_an_outline_that_cannot_be_read_names_its_line_and_never_its_text(self):
        cases = {
            'Audience: x\n': 'Line 1: the outline starts with "# <course title>"',
            '# C\n### Lesson 1: L\n': 'Line 2: a lesson belongs to a phase',
            '# C\n## Phase 1: P\n### Lesson 1: SECRET\nPurpose: p\nActivities: lecture\n':
                'Line 5: activities are explanation, practice or assessment, comma separated',
            '# C\n## Phase 1: P\n### Lesson 1: L\nPurpose: p\nActivities: practice\n':
                'Line 5: a lesson needs a purpose, its activities and at least one outcome',
            '# C\n## Phase 1: P\n## Phase 2: Q\n': 'Line 3: a phase needs at least one lesson',
            '# C\n## Phase 1: P\n### Lesson 1: L\nPurpose: p\nActivities: practice\nOutcomes:\n- o\nNotes: SECRET\n':
                'Line 8: a lesson has "Purpose:", "Activities:" and "Outcomes:" with one outcome per "- " line',
            '# C\n## Chapter 1\n': 'Line 2: a phase heading reads "## Phase <n>: <title>"',
            '# C\n## Phase 1: P\n### Lesson 1: A\nPurpose: p\nActivities: practice\nOutcomes:\n- o\n'
            '### Lesson 1: B\nPurpose: p\nActivities: practice\nOutcomes:\n- o\n': 'Lesson keys must be unique',
        }
        for text, message in cases.items():
            with self.subTest(message=message):
                with self.assertRaises(TeacherSyllabusError) as raised:
                    parse_outline(text)
                self.assertEqual(str(raised.exception), message)
                self.assertNotIn('SECRET', str(raised.exception))


class ChecksTest(unittest.TestCase):
    def test_a_structure_has_unique_lessons_activities_and_outcomes(self):
        checked(structure(('P', [lesson('a'), lesson('b')])))
        cases = {
            'Lesson keys must be unique': structure(('P', [lesson('a')]), ('Q', [lesson('a')])),
            'A lesson lists an activity twice': structure(('P', [lesson('a', intents=('PRACTICE', 'PRACTICE'))])),
            'A lesson lists an outcome twice': structure(('P', [lesson('a', outcomes=('Same', 'Same'))])),
            'A lesson key has letters, digits, dots, dashes or underscores only':
                structure(('P', [lesson('a key:1')])),
            f'A course has at most {LESSONS} lessons':
                structure(('P', [lesson(f'l{i}') for i in range(LESSONS + 1)])),
        }
        for message, draft in cases.items():
            with self.subTest(message=message), self.assertRaises(TeacherSyllabusError) as raised:
                checked(draft)
            self.assertEqual(str(raised.exception), message)

    def test_a_lesson_needs_an_activity_and_an_outcome_and_a_phase_a_lesson(self):
        for value in (lesson('a', intents=()), lesson('a', outcomes=()), lesson('a', title='  ')):
            with self.subTest(value=value), self.assertRaises(ValueError):
                structure(('P', [value]))
        with self.assertRaises(ValueError):
            structure(('P', []))

    def test_no_aimpro_field_is_accepted(self):
        with self.assertRaises(ValueError):
            structure(('P', [{**lesson('a'), 'source_target_id': 't'}]))

    def test_the_required_kinds_follow_the_planned_activities(self):
        self.assertEqual(required_kinds(structure(('P', [lesson('a')]))), ('SYLLABUS', 'TEACHER_CONTENT'))
        self.assertEqual(required_kinds(structure(('P', [lesson('a', intents=('PRACTICE', 'ASSESS'))]))),
                         ('SYLLABUS', 'ASSESSMENT', 'TRAINER_CONTENT'))
        self.assertEqual(required_kinds(parse_outline(outline('biology'))),
                         ('SYLLABUS', 'ASSESSMENT', 'TEACHER_CONTENT', 'TRAINER_CONTENT'))


class ComparisonTest(unittest.TestCase):
    def test_a_course_without_a_structure_gets_every_lesson_added(self):
        comparison = compare(None, structure(('P', [lesson('a'), lesson('b')])))
        self.assertEqual(statuses(comparison), [('ADDED', 'a'), ('ADDED', 'b')])
        self.assertFalse(comparison.title_changed or comparison.order_changed)
        self.assertEqual(comparison.phases_added, ('P',))

    def test_lessons_are_paired_by_key_not_by_title_or_position(self):
        before = structure(('P', [lesson('a', title='Old'), lesson('b'), lesson('c')]))
        after = structure(('P', [lesson('b'), lesson('a', title='New', outcomes=('Outcome', 'Another'))]),
                          ('Q', [lesson('d'), lesson('c')]), title='Renamed')
        comparison = compare(before, after)
        self.assertEqual(statuses(comparison), [('UNCHANGED', 'b'), ('CHANGED', 'a'), ('ADDED', 'd'),
                                                ('CHANGED', 'c')])
        self.assertEqual(comparison.lessons[1].changed_fields, ('title', 'outcomes'))
        self.assertEqual(comparison.lessons[3].changed_fields, ('phase',))
        self.assertEqual((comparison.lessons[3].previous_phase, comparison.lessons[3].phase), ('P', 'Q'))
        self.assertEqual((comparison.lessons[1].before.title, comparison.lessons[1].after.title), ('Old', 'New'))
        self.assertTrue(comparison.title_changed)
        self.assertTrue(comparison.order_changed)
        self.assertEqual((comparison.phases_added, comparison.phases_removed), (('Q',), ()))

    def test_a_removed_lesson_follows_the_lesson_before_it(self):
        before = structure(('P', [lesson('a'), lesson('b'), lesson('c')]))
        after = structure(('P', [lesson('a'), lesson('c', purpose='Other')]))
        comparison = compare(before, after)
        self.assertEqual(statuses(comparison), [('UNCHANGED', 'a'), ('REMOVED', 'b'), ('CHANGED', 'c')])
        self.assertEqual(comparison.lessons[2].changed_fields, ('purpose',))
        self.assertEqual(statuses(compare(before, structure(('P', [lesson('c')])))),
                         [('REMOVED', 'a'), ('REMOVED', 'b'), ('UNCHANGED', 'c')])


@on_both_backends
class TeacherCourseTest(unittest.TestCase):
    def setUp(self):
        block_network(self, 'A teacher-led course must not use the network')
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = LearningStore(new_store_location(self, temp.name, 'teacher.sqlite'))
        self.addCleanup(self.store.close)
        models = Mock(side_effect=AssertionError('A teacher syllabus never constructs a model'))
        self.service = LearningService(self.store, load_contract(), trusted_policy(), models)
        self.service.bootstrap(AUTH, 'admin')
        self.service.bootstrap(DELIVERY, 'admin')

    def propose(self, draft, request_id='structure', revises=None):
        response = self.service.propose_teacher_syllabus(AUTH, 'admin', draft, request_id=request_id,
                                                         revises=revises)
        self.assertEqual((response.kind, response.application_status), ('PROPOSAL', 'pending'))
        return response.proposal_refs[0]

    def decide_and_apply(self, proposal, operation='apply'):
        self.service.decide(AUTH, 'admin', proposal, 'APPROVE', 'My own course structure')
        self.service.apply(AUTH, 'admin', proposal, operation)

    def tree(self):
        context = self.service._context(AUTH, 'admin')
        snapshot = context.snapshot
        design = snapshot.get(EntityRef.model_validate(snapshot.context.fields['learningDesign']))

        def node(ref):
            value = snapshot.get(EntityRef.model_validate(ref))
            return (value.fields['kind'], value.fields['name'],
                    [node(child) for child in value.fields.get('children', [])])
        return node(design.fields['root'])

    def test_the_teacher_proposes_decides_and_applies_their_own_structure(self):
        draft = parse_outline(outline('biology'))
        proposal = self.propose(draft)
        self.assertEqual(self.store.read_context(AUTH).fields.get('learningDesign'), None)
        found, refined, current, design = self.service.teacher_syllabus_proposal(AUTH, 'admin', proposal.id)
        self.assertEqual((found.artifact.draft, found.artifact.written_by, refined, current, design),
                         (draft, 'admin', None, None, 'NONE'))
        self.assertEqual(found.proposal.fields['status'], 'AWAITING_DECISION')
        self.decide_and_apply(proposal)
        kind, name, phases = self.tree()
        self.assertEqual((kind, name), ('PHASE', 'Cell biology for first-year students'))
        self.assertEqual([(k, n, [c[1] for c in lessons]) for k, n, lessons in phases], [
            ('PHASE', 'The cell and its parts', ['The cell and its membranes', 'Organelles and their functions']),
            ('PHASE', 'Information and energy in the cell', ['DNA, transcription and translation',
                                                              'Cell division: mitosis and meiosis',
                                                              'Cellular respiration and photosynthesis'])])
        snapshot = self.service._context(AUTH, 'admin').snapshot
        outcomes = sorted(e.fields['statement'] for e in snapshot.active_domain() if e.type == 'LearningOutcome')
        self.assertEqual(outcomes, sorted(o for l in draft.lessons() for o in l.outcomes))
        topics = {e.fields['name']: e.fields['definition'] for e in snapshot.active_domain() if e.type == 'Topic'}
        self.assertEqual(topics['Organelles and their functions'],
                         'Students connect each organelle to the work it does for the cell.')
        _, _, current, design = self.service.teacher_syllabus_proposal(AUTH, 'admin', proposal.id)
        self.assertEqual((current.proposal.ref.id, design), (proposal.id, 'TEACHER_SYLLABUS'))

    def test_a_request_is_replayed_and_a_different_one_under_the_same_id_is_refused(self):
        draft = parse_outline(outline('software-engineering'))
        first = self.propose(draft)
        self.assertEqual(self.propose(draft), first)
        with self.assertRaises(ValueError):
            self.propose(draft.model_copy(update={'title': 'Another'}))
        self.assertEqual(len(self.store.owned(AUTH, 'ChangeProposal')), 1)

    def test_a_revision_is_compared_with_the_applied_structure_lesson_by_lesson(self):
        draft = parse_outline(outline('biology'))
        applied = self.propose(draft)
        self.decide_and_apply(applied)
        lessons = [l.model_dump() for l in draft.phases[1].lessons]
        lessons[0]['purpose'] = 'Students follow a gene to its protein, step by step.'
        revised = draft.model_copy(update={'phases': (draft.phases[0], draft.phases[1].model_copy(update={
            'lessons': tuple(TeacherLesson.model_validate(l) for l in lessons[:2])}))})
        revision = self.propose(revised, request_id='revision', revises=applied.id)
        found, refined, current, design = self.service.teacher_syllabus_proposal(AUTH, 'admin', revision.id)
        self.assertEqual((refined.proposal.id, current.proposal.id, design), (applied.id, applied.id, 'TEACHER_SYLLABUS'))
        self.assertEqual(found.artifact.revises.id, applied.id)
        comparison = compare(current.artifact.draft, found.artifact.draft)
        self.assertEqual(statuses(comparison), [('UNCHANGED', 'lesson-1'), ('UNCHANGED', 'lesson-2'),
                                                ('CHANGED', 'lesson-3'), ('UNCHANGED', 'lesson-4'),
                                                ('REMOVED', 'lesson-5')])
        self.assertEqual(comparison.lessons[2].changed_fields, ('purpose',))
        self.decide_and_apply(revision, 'apply-revision')
        self.assertEqual(len(self.tree()[2][1][2]), 2)

    def test_only_content_authority_proposes_and_a_learner_reads_no_proposal(self):
        draft = parse_outline(outline('biology'))
        with self.assertRaises(ValueError):
            self.service.propose_teacher_syllabus(DELIVERY, 'learner', draft, request_id='learner')
        proposal = self.propose(draft)
        with self.assertRaises(AuthorizationError):
            self.service.teacher_syllabus_proposal(DELIVERY, 'learner', proposal.id)
        with self.assertRaises(NoTeacherSyllabus):
            self.service.teacher_syllabus_proposal(AUTH, 'admin', 'proposal-unknown')

    def test_an_unchecked_structure_records_nothing(self):
        bad = structure(('P', [lesson('a'), lesson('a')]))
        with self.assertRaises(TeacherSyllabusError):
            self.service.propose_teacher_syllabus(AUTH, 'admin', bad, request_id='bad')
        self.assertEqual(self.store.owned(AUTH, 'ChangeProposal'), ())

    def test_a_revision_names_a_teacher_syllabus_proposal_of_this_course(self):
        with self.assertRaises(NoTeacherSyllabus):
            self.propose(parse_outline(outline('biology')), revises='proposal-unknown')

    def syllabus_of(self, proposal):
        context = self.service._context(AUTH, 'admin')
        return proposed(self.store, context, proposal.id).syllabus

    def initialize(self, syllabus, request_id='init'):
        command = ProjectInitialization(project_id='biology', syllabus=syllabus.ref,
                                        base_context=self.store.read_context(AUTH).ref)
        return self.service.initialize_authoring_project(AUTH, 'admin', command, request_id=request_id)

    def test_a_project_starts_from_the_applied_structure_without_a_source(self):
        draft = structure(('P', [lesson('a'), lesson('b', intents=('PRACTICE',))]))
        proposal = self.propose(draft)
        syllabus = self.syllabus_of(proposal)
        with self.assertRaises(ValueError):
            self.initialize(syllabus, 'too-early')
        self.decide_and_apply(proposal)
        project = self.initialize(syllabus)
        self.decide_and_apply(project.proposal, 'apply-project')
        inspection = self.service.inspect_authoring_project(AUTH, 'admin', 'biology')
        self.assertEqual(inspection.manifest.required_kinds, ('SYLLABUS', 'TEACHER_CONTENT', 'TRAINER_CONTENT'))
        self.assertEqual([(a.key, a.kind) for a in inspection.manifest.artifacts], [('syllabus', 'SYLLABUS')])
        self.assertIsNone(inspection.approval_error)
        self.assertEqual(inspection.stale_dependencies, ())
        self.assertEqual(inspection.manifest.design, proposed(
            self.store, self.service._context(AUTH, 'admin'), proposal.id).artifact.outline)
        # What the rest of the path refuses until S17/S18 (listed in the handoff).
        with self.assertRaises(ValueError) as raised:
            self.service.approved_project_syllabus(AUTH, 'admin', project.project)
        self.assertEqual(str(raised.exception), TEACHER_LED_GENERATORS)
        domain = next(EntityRef.model_validate(m) for m in self.store.read_context(AUTH).fields['models']
                      if m['id'].startswith('authoring-project:'))
        with self.assertRaises(ValueError) as raised:
            self.service.propose_release(AUTH, 'admin', ReleaseCommand(
                base_context=self.store.read_context(AUTH).ref, project=project.project, domain=domain),
                request_id='release')
        self.assertIn('missing or stale authoring artifacts', str(raised.exception))

    def test_a_new_structure_in_the_project_brings_the_kinds_its_lessons_plan(self):
        first = self.propose(structure(('P', [lesson('a')])))
        self.decide_and_apply(first)
        project = self.initialize(self.syllabus_of(first))
        self.decide_and_apply(project.proposal, 'apply-project')
        second = self.propose(structure(('P', [lesson('a', intents=('EXPLAIN', 'ASSESS'))])), 'second',
                              revises=first.id)
        self.decide_and_apply(second, 'apply-second')
        syllabus = self.syllabus_of(second)
        artifact = proposed(self.store, self.service._context(AUTH, 'admin'), second.id).artifact
        inspection = self.service.inspect_authoring_project(AUTH, 'admin', 'biology')
        _, (expected,), _, _ = _teacher_selection(self.store, self.service._context(AUTH, 'admin'), syllabus.ref)
        revision = self.service.revise_authoring_project(AUTH, 'admin', ProjectRevision(
            project=inspection.project, base_context=self.store.read_context(AUTH).ref, design=artifact.outline,
            artifacts=(expected,), explanation='The new course structure'), request_id='revise')
        self.decide_and_apply(revision.proposal, 'apply-revision')
        inspection = self.service.inspect_authoring_project(AUTH, 'admin', 'biology')
        self.assertEqual(inspection.manifest.required_kinds, ('SYLLABUS', 'ASSESSMENT', 'TEACHER_CONTENT'))
        self.assertEqual(inspection.manifest.artifacts[0].resource, syllabus.ref)


if __name__ == '__main__':
    unittest.main()
