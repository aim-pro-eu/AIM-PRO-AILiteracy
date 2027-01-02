import { cleanup, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';

import en from '../src/i18n/en.json';
import { complete, draftOf, emptyForm, formOf, moved, newLesson } from '../src/features/structure/structure';
import type { Reply } from './harness';
import { renderStudio, SESSION } from './harness';

const provenance = { origin: 'GENERATED_PROPOSAL', responsible: 'admin', sources: [] };
const entity = (type: string, id: string, version: string, fields: Record<string, unknown>) =>
  ({ type, id, version, fields, provenance });
const ref = (type: string, id: string, version = '1') => ({ type, id, version });

const SYLLABUS_ID = 'teacher-syllabus-0a1b:syllabus';
const DESIGN_ID = 'teacher-syllabus-0a1b:design';

const lesson = (key: string, title: string, fields: Record<string, unknown> = {}) => ({
  key, title, purpose: `Purpose of ${title}.`, planned_intents: ['EXPLAIN'], outcomes: [`Outcome of ${title}.`], ...fields,
});
const DRAFT = {
  kind: 'TEACHER_SYLLABUS', title: 'Cell biology', audience: 'First-year students', language: 'en', description: null,
  phases: [{ title: 'The cell', lessons: [lesson('lesson-1', 'Membranes'), lesson('lesson-2', 'Organelles')] }],
};
const record = (id: string, status: string, draft = DRAFT, revises: unknown = null) =>
  ({ proposal: ref('ChangeProposal', id), status, written_by: 'admin', draft, revises });
const row = (status: string, key: string, before: unknown, after: unknown, changed: string[] = [], phases = ['The cell', 'The cell']) =>
  ({ status, key, phase: phases[1], previous_phase: before && after ? phases[0] : null, before, after, changed_fields: changed });

const signedIn: Reply = { status: 200, body: SESSION };
const CONTEXT = entity('ExecutionContext', 'ctx', 'c1', { status: 'DRAFT', mode: 'PREPARATION', models: [] });
const proposal = (id: string, status: string) => entity('ChangeProposal', id, '2', {
  status, proposedChange: "Review the teacher's course structure.", findings: [], baseContextVersion: 'c1',
  candidateDefinitions: [ref('Resource', SYLLABUS_ID)],
});
const summary = (context: unknown, ...entities: unknown[]): Reply =>
  ({ status: 200, body: { context, entities: [context, ...entities], findings: [] } });
const pending = (...proposals: ReturnType<typeof proposal>[]): Reply => ({ status: 200, body: {
  proposals: proposals.map((item) => ({ proposal: item, candidates: [], review_payload_key: 'key-1' })) } });
const admin = entity('Participant', 'ctx:participant:admin', '1', { subjectKey: 'admin', roles: ['ADMINISTRATOR', 'CONTENT_RESPONSIBLE'] });

afterEach(cleanup);

describe('structure model', () => {
  it('turns the form into the draft the API takes: trimmed text, one outcome per line, activities in order', () => {
    const form = formOf(DRAFT as never);
    form.phases[0]!.lessons[0] = { ...form.phases[0]!.lessons[0]!, title: ' Membranes ',
      intents: ['ASSESS', 'EXPLAIN'], outcomes: ' First \n\n Second ' };
    const draft = draftOf({ ...form, description: '  ' });
    expect(draft.phases[0]!.lessons[0]).toEqual({ key: 'lesson-1', title: 'Membranes', purpose: 'Purpose of Membranes.',
      planned_intents: ['EXPLAIN', 'ASSESS'], outcomes: ['First', 'Second'] });
    expect(draft.description).toBeNull();
    expect(draft.kind).toBe('TEACHER_SYLLABUS');
  });

  it('gives a new lesson a key no other lesson has, and checks what the form lacks', () => {
    const form = emptyForm();
    expect(form.phases[0]!.lessons[0]!.key).toBe('lesson-1');
    expect(complete(form)).toBe(false);
    const filled = formOf(DRAFT as never);
    expect(complete(filled)).toBe(true);
    expect(newLesson(filled).key).toBe('lesson-3');
    expect(complete({ ...filled, phases: [...filled.phases, { title: 'Empty', lessons: [] }] })).toBe(false);
    expect(moved([1, 2, 3], 2, 1)).toEqual([1, 2, 3]);
    expect(moved([1, 2, 3], 1, -1)).toEqual([2, 1, 3]);
  });
});

describe('course structure form', () => {
  it('reads the teacher outline into the form and proposes the structure', async () => {
    const outline = '# Cell biology\n## Phase 1: The cell\n### Lesson 1: Membranes\n…';
    const { requests, router } = await renderStudio({
      'GET /auth/session': [signedIn],
      'POST /contexts/ctx/teacher-syllabus-outlines': [{ status: 200, body: DRAFT }],
      'POST /contexts/ctx/teacher-syllabus-proposals': [{ status: 200, body: { proposal: ref('ChangeProposal', 'p-structure') } }],
      'GET /contexts/ctx': [summary(CONTEXT, admin, proposal('p-structure', 'AWAITING_DECISION'))],
      'GET /contexts/ctx/pending-proposals': [pending(proposal('p-structure', 'AWAITING_DECISION'))],
      'GET /contexts/ctx/teacher-syllabus-proposals/p-structure': [{ status: 200, body: {
        syllabus: record('p-structure', 'AWAITING_DECISION'), refined: null, compared_with_refined: null,
        course_design: 'NONE', current: null, compared_with_current: { title_changed: false, audience_changed: false,
          phases_added: ['The cell'], phases_removed: [], order_changed: false,
          lessons: DRAFT.phases[0]!.lessons.map((item) => row('ADDED', item.key, null, item)) } } }],
    }, '/studio/contexts/ctx/structure');
    expect(await screen.findByRole('heading', { name: en.structure.heading, level: 1 })).toBeTruthy();
    // An empty lesson is not sent.
    fireEvent.click(screen.getByRole('button', { name: en.structure.submit }));
    expect(screen.getAllByText(en.structure.required).length).toBeGreaterThan(0);
    fireEvent.change(screen.getByLabelText(en.structure.import.text), { target: { value: outline } });
    fireEvent.click(screen.getByRole('button', { name: en.structure.import.submit }));
    expect(await screen.findByText(en.structure.import.read)).toBeTruthy();
    const lessons = screen.getAllByTestId('structure-lesson');
    expect(lessons).toHaveLength(2);
    expect((within(lessons[1]!).getByLabelText(en.structure.field.title) as HTMLInputElement).value).toBe('Organelles');
    fireEvent.change(within(lessons[1]!).getByLabelText(en.structure.field.outcomes),
      { target: { value: 'Name the organelles.\nRelate them to proteins.' } });
    fireEvent.click(within(lessons[1]!).getByLabelText(en.review.syllabus.intent.PRACTICE));
    fireEvent.click(screen.getByRole('button', { name: en.structure.submit }));
    await waitFor(() => expect(router.state.location.pathname).toBe('/studio/contexts/ctx/review/p-structure'));
    const [read, proposed] = requests.filter((request) => request.method === 'POST');
    expect(await read!.json()).toEqual({ text: outline });
    expect(read!.headers.get('X-CSRF-Token')).toBe('csrf-1');
    const body = await proposed!.json() as { request_id: string; revises: unknown; draft: typeof DRAFT };
    expect([body.request_id, body.revises]).toEqual(['request-1', null]);
    expect(body.draft.phases[0]!.lessons[1]).toEqual({ key: 'lesson-2', title: 'Organelles',
      purpose: 'Purpose of Organelles.', planned_intents: ['EXPLAIN', 'PRACTICE'],
      outcomes: ['Name the organelles.', 'Relate them to proteins.'] });
    // The proposal page shows the structure in words, compared with a course that has none.
    const words = await screen.findByRole('region', { name: 'The course structure: Cell biology' });
    expect(within(words).getByText('Purpose of Membranes.')).toBeTruthy();
    const current = screen.getByRole('region', { name: en.structure.compare.currentHeading });
    expect(within(current).getByText(en.structure.compare.none)).toBeTruthy();
    expect(within(current).getAllByText(en.review.syllabus.status.added)).toHaveLength(2);
    expect(screen.getByText(en.structure.view.title)).toBeTruthy();
    expect(screen.getByRole('link', { name: en.structure.view.edit }).getAttribute('href'))
      .toBe('/studio/contexts/ctx/structure?from=p-structure');
  });

  it('shows the fixed reason, with its line, when an outline cannot be read', async () => {
    await renderStudio({
      'GET /auth/session': [signedIn],
      'POST /contexts/ctx/teacher-syllabus-outlines': [{ status: 422, body: {
        error: 'validation', detail: 'Line 2: a lesson belongs to a phase', request_id: 'r' } }],
    }, '/studio/contexts/ctx/structure');
    fireEvent.change(await screen.findByLabelText(en.structure.import.text), { target: { value: '# C\n### Lesson 1: A' } });
    fireEvent.click(screen.getByRole('button', { name: en.structure.import.submit }));
    expect(await screen.findByText('Refused: Line 2: a lesson belongs to a phase')).toBeTruthy();
  });

  it('starts a revision from a structure proposal and names it', async () => {
    const { requests } = await renderStudio({
      'GET /auth/session': [signedIn],
      'GET /contexts/ctx/teacher-syllabus-proposals/p-applied': [{ status: 200, body: {
        syllabus: record('p-applied', 'APPLIED'), refined: null, compared_with_refined: null, course_design: 'TEACHER_SYLLABUS',
        current: record('p-applied', 'APPLIED'), compared_with_current: { title_changed: false, audience_changed: false,
          phases_added: [], phases_removed: [], order_changed: false, lessons: [] } } }],
      'POST /contexts/ctx/teacher-syllabus-proposals': [{ status: 422, body: {
        error: 'validation', detail: 'Lesson keys must be unique', request_id: 'r' } }],
    }, '/studio/contexts/ctx/structure?from=p-applied');
    expect(await screen.findByText(en.structure.introRevision)).toBeTruthy();
    expect(await screen.findAllByTestId('structure-lesson')).toHaveLength(2);
    fireEvent.click(screen.getByRole('button', { name: en.structure.submit }));
    expect(await screen.findByText('Refused: Lesson keys must be unique')).toBeTruthy();
    const [sent] = requests.filter((request) => request.method === 'POST');
    expect((await sent!.json() as { revises: string }).revises).toBe('p-applied');
  });
});

describe('structure proposal', () => {
  it('compares a revision with the applied structure lesson by lesson, a moved lesson by its phase', async () => {
    const moved = lesson('lesson-2', 'Organelles');
    const revised = { ...DRAFT, phases: [{ title: 'The cell', lessons: [lesson('lesson-1', 'Membranes', { purpose: 'New purpose.' })] },
      { title: 'Inside the cell', lessons: [moved] }] };
    await renderStudio({
      'GET /auth/session': [signedIn],
      'GET /contexts/ctx': [summary(CONTEXT, admin, proposal('p-revision', 'AWAITING_DECISION'))],
      'GET /contexts/ctx/pending-proposals': [pending(proposal('p-revision', 'AWAITING_DECISION'))],
      'GET /contexts/ctx/teacher-syllabus-proposals/p-revision': [{ status: 200, body: {
        syllabus: record('p-revision', 'AWAITING_DECISION', revised, ref('ChangeProposal', 'p-applied', '3')),
        refined: null, compared_with_refined: null, course_design: 'TEACHER_SYLLABUS', current: record('p-applied', 'APPLIED'),
        compared_with_current: { title_changed: false, audience_changed: false, phases_added: ['Inside the cell'],
          phases_removed: [], order_changed: false, lessons: [
            row('CHANGED', 'lesson-1', DRAFT.phases[0]!.lessons[0], revised.phases[0]!.lessons[0], ['purpose']),
            row('CHANGED', 'lesson-2', moved, moved, ['phase'], ['The cell', 'Inside the cell'])] } } }],
    }, '/studio/contexts/ctx/review/p-revision');
    const current = await screen.findByRole('region', { name: en.structure.compare.currentHeading });
    expect(within(current).getByText('The course follows “Cell biology”.')).toBeTruthy();
    expect(within(current).getByText('New phase: Inside the cell')).toBeTruthy();
    const rows = within(current).getAllByRole('listitem').filter((item) => item.dataset.status);
    expect(rows.map((item) => item.dataset.status)).toEqual(['CHANGED', 'CHANGED']);
    expect(within(rows[0]!).getByText('Purpose of Membranes.')).toBeTruthy();
    expect(within(rows[0]!).getByText('New purpose.')).toBeTruthy();
    expect(within(rows[1]!).getByText(en.structure.field.phase)).toBeTruthy();
    expect(within(rows[1]!).getByText('The cell')).toBeTruthy();
    expect(within(rows[1]!).getByText('Inside the cell')).toBeTruthy();
    // A structure proposal is decided like any other.
    expect(screen.getByRole('button', { name: en.review.decision.submit })).toBeTruthy();
  });
});

describe('course overview', () => {
  const design = entity('LearningDesign', DESIGN_ID, '1', { name: 'Cell biology', root: ref('ProcessNode', 'n-course'),
    outcomes: [ref('LearningOutcome', 'o-1')], strategies: [] });
  const applied = entity('ChangeProposal', 'p-applied', '3', { status: 'APPLIED', proposedChange: 'Structure.', findings: [],
    candidateDefinitions: [ref('Resource', SYLLABUS_ID)] });
  const syllabus = entity('Resource', SYLLABUS_ID, '1', { title: 'Teacher syllabus: Cell biology', usageConditions: 'x',
    contentOrLocator: JSON.stringify({ format: 'teacher-syllabus', format_version: 1, context_id: 'ctx',
      outline: ref('LearningDesign', DESIGN_ID), lessons: [], draft: DRAFT, written_by: 'admin' }) });
  const records = [
    design, applied, syllabus, admin,
    entity('ProcessNode', 'n-course', '1', { name: 'Cell biology', kind: 'PHASE', children: [ref('ProcessNode', 'n-phase')] }),
    entity('ProcessNode', 'n-phase', '1', { name: 'The cell', kind: 'PHASE', children: [ref('ProcessNode', 'n-1')] }),
    entity('ProcessNode', 'n-1', '1', { name: 'Membranes', kind: 'UNIT', outcomes: [ref('LearningOutcome', 'o-1')] }),
    entity('LearningOutcome', 'o-1', '1', { statement: 'Outcome of Membranes.', topics: [ref('Topic', 't-1')] }),
    entity('Topic', 't-1', '1', { name: 'Membranes', definition: 'Purpose of Membranes.' }),
  ];

  it('shows the teacher structure by phase and links a new version of it', async () => {
    const context = { ...CONTEXT, fields: { ...CONTEXT.fields, learningDesign: ref('LearningDesign', DESIGN_ID) } };
    await renderStudio({
      'GET /auth/session': [signedIn],
      'GET /contexts/ctx': [summary(context, ...records)],
      'GET /contexts/ctx/pending-proposals': [pending()],
    }, '/studio/contexts/ctx/course');
    const structure = await screen.findByRole('region', { name: en.course.structure.heading });
    expect(within(structure).getByText('Course structure in use: Cell biology')).toBeTruthy();
    expect(within(structure).getByText('Written by admin.')).toBeTruthy();
    expect(within(structure).getByText('Phase 1: The cell')).toBeTruthy();
    expect(within(structure).getByText('Purpose of Organelles.')).toBeTruthy();
    // The lessons' topics are no competences.
    expect(screen.queryByText(en.course.outcomes.competencesHeading)).toBeNull();
    expect(screen.getByRole('link', { name: en.course.reviseStructure }).getAttribute('href'))
      .toBe('/studio/contexts/ctx/structure?from=p-applied');
  });

  it('offers a new course both ways to start: the teacher structure or an AIM-PRO model', async () => {
    await renderStudio({
      'GET /auth/session': [signedIn],
      'GET /contexts/ctx': [summary(CONTEXT, admin)],
      'GET /contexts/ctx/pending-proposals': [pending()],
    }, '/studio/contexts/ctx/course');
    expect((await screen.findByRole('link', { name: en.course.writeStructure })).getAttribute('href'))
      .toBe('/studio/contexts/ctx/structure');
    expect(screen.getByRole('link', { name: en.course.build })).toBeTruthy();
  });
});
