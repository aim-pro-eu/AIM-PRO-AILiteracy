"""A teacher-led course through the API (S16, D40 option A): created without an upload, structured by its teacher.

The teacher creates the course, reads their outline into a structure without a model, proposes it, decides and
applies it themselves; a revision is compared with the applied structure lesson by lesson. No model, no network.
"""

from pathlib import Path

from learning.contracts import Entity, EntityRef
from tests.services.test_authoring_courses_api import COURSE, CoursesApiCase
from tests.store_backends import on_both_backends


EXAMPLES = Path(__file__).resolve().parents[2] / 'examples' / 'teacher-led'


def outline(course='biology'):
    return (EXAMPLES / course / 'outline.md').read_text(encoding='utf-8')


@on_both_backends
class TeacherSyllabusApiTest(CoursesApiCase):
    def setUp(self):
        super().setUp()
        self.created(self.create())

    def read(self, text, client=None, csrf=True):
        return self.post(client or self.staff, f'/contexts/{COURSE}/teacher-syllabus-outlines', {'text': text},
                         csrf=csrf)

    def propose(self, draft, request_id='structure-1', revises=None, client=None):
        return self.post(client or self.staff, f'/contexts/{COURSE}/teacher-syllabus-proposals',
                         {'request_id': request_id, 'draft': draft, 'revises': revises})

    def view(self, proposal, client=None):
        return (client or self.staff).get(f'/contexts/{COURSE}/teacher-syllabus-proposals/{proposal.id}')

    def proposed(self, draft, **kwargs):
        response = self.propose(draft, **kwargs)
        self.assertEqual(response.status_code, 200, response.text)
        return EntityRef.model_validate(response.json()['proposal'])

    def approve_apply(self, proposal, operation):
        pending = self.staff.get(f'/contexts/{COURSE}/pending-proposals').json()['proposals']
        item = next(p for p in pending if p['proposal']['id'] == proposal.id)
        ref = Entity.model_validate(item['proposal']).ref
        self.ok(self.decide(self.staff, COURSE, ref, item['review_payload_key'], reason='My own structure'))
        self.ok(self.apply(self.staff, COURSE, ref, operation))

    def test_the_teacher_reads_proposes_decides_and_applies_their_structure(self):
        response = self.read(outline())
        self.assertEqual(response.status_code, 200, response.text)
        draft = response.json()
        self.assertEqual(draft['title'], 'Cell biology for first-year students')
        self.assertEqual([len(p['lessons']) for p in draft['phases']], [2, 3])
        # Reading an outline records nothing.
        self.assertEqual(self.staff.get(f'/contexts/{COURSE}/pending-proposals').json()['proposals'], [])
        proposal = self.proposed(draft)
        view = self.view(proposal)
        self.assertEqual(view.status_code, 200, view.text)
        self.assertEqual(view.headers['cache-control'], 'no-store')
        body = view.json()
        self.assertEqual((body['syllabus']['status'], body['syllabus']['written_by'], body['syllabus']['draft']),
                         ('AWAITING_DECISION', 'admin', draft))
        self.assertEqual((body['course_design'], body['current'], body['refined'], body['compared_with_refined']),
                         ('NONE', None, None, None))
        self.assertEqual({row['status'] for row in body['compared_with_current']['lessons']}, {'ADDED'})
        self.approve_apply(proposal, 'apply-structure')
        summary = self.staff.get(f'/contexts/{COURSE}').json()
        self.assertEqual(summary['context']['fields']['learningDesign']['type'], 'LearningDesign')
        body = self.view(proposal).json()
        self.assertEqual((body['course_design'], body['current']['proposal']['id'], body['syllabus']['status']),
                         ('TEACHER_SYLLABUS', proposal.id, 'APPLIED'))

    def test_a_revision_is_compared_with_the_applied_structure_lesson_by_lesson(self):
        draft = self.read(outline()).json()
        applied = self.proposed(draft)
        self.approve_apply(applied, 'apply-structure')
        draft['phases'][0]['lessons'][1]['outcomes'].append('Explain why plant cells have a cell wall.')
        draft['phases'][1]['lessons'].pop()
        revision = self.proposed(draft, request_id='structure-2', revises=applied.id)
        body = self.view(revision).json()
        self.assertEqual((body['refined']['proposal']['id'], body['current']['proposal']['id']),
                         (applied.id, applied.id))
        self.assertEqual(body['syllabus']['revises']['id'], applied.id)
        rows = [(r['status'], r['key'], r['changed_fields']) for r in body['compared_with_current']['lessons']]
        self.assertEqual(rows, [('UNCHANGED', 'lesson-1', []), ('CHANGED', 'lesson-2', ['outcomes']),
                                ('UNCHANGED', 'lesson-3', []), ('UNCHANGED', 'lesson-4', []),
                                ('REMOVED', 'lesson-5', [])])

    def test_an_outline_or_a_structure_that_fails_a_check_answers_422_with_a_fixed_text(self):
        response = self.read('# Course\n### Lesson 1: A private title\n')
        self.assertEqual(self.refused(response, 422, 'validation'), 'Line 2: a lesson belongs to a phase')
        self.assertNotIn('private', response.text)
        draft = self.read(outline('software-engineering')).json()
        draft['phases'][1]['lessons'][0]['key'] = draft['phases'][0]['lessons'][0]['key']
        self.assertEqual(self.refused(self.propose(draft), 422, 'validation'), 'Lesson keys must be unique')
        unknown = 'No course structure proposal under this id'
        self.assertEqual(self.refused(self.propose(self.read(outline()).json(), revises='proposal-unknown'), 404,
                                      'not_found'), unknown)
        self.assertEqual(self.refused(self.view(EntityRef(type='ChangeProposal', id='proposal-unknown',
                                                          version='1')), 404, 'not_found'), unknown)

    def test_writes_need_the_csrf_token_and_a_learner_neither_reads_nor_proposes(self):
        self.assertEqual(self.read(outline(), csrf=False).status_code, 403)
        self.assertEqual(self.read(outline(), client=self.learner).status_code, 403)
        draft = self.read(outline()).json()
        proposal = self.proposed(draft)
        self.assertEqual(self.propose(draft, request_id='learner', client=self.learner).status_code, 403)
        self.assertEqual(self.view(proposal, client=self.learner).status_code, 403)
