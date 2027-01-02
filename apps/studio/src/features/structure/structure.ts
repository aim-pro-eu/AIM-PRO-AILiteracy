import type { Entity, EntityRef, JsonValue, TeacherSyllabusDraft, TeacherSyllabusView } from '../review/reviewApi';

/**
 * The teacher's own course structure (S16, D40): phases and lessons in the teacher's words, without an AIM-PRO
 * export. The form edits it as text; the API runs the checks again and answers with a fixed text when one fails.
 */
export type Phase = TeacherSyllabusDraft['phases'][number];
export type Lesson = Phase['lessons'][number];
export type Intent = Lesson['planned_intents'][number];
type Comparison = TeacherSyllabusView['compared_with_current'];
export type LessonRow = Comparison['lessons'][number];
export type LessonField = LessonRow['changed_fields'][number];

export const INTENTS: readonly Intent[] = ['EXPLAIN', 'PRACTICE', 'ASSESS'];

/** A lesson in the form: its outcomes are one per line. */
export interface LessonForm {
  key: string;
  title: string;
  purpose: string;
  intents: Intent[];
  outcomes: string;
}

export interface PhaseForm {
  title: string;
  lessons: LessonForm[];
}

export interface StructureForm {
  title: string;
  audience: string;
  language: string;
  description: string;
  phases: PhaseForm[];
}

const allLessons = (form: StructureForm) => form.phases.flatMap((phase) => phase.lessons);

/** A lesson key no other lesson of the form has: `lesson-<n>`, as an imported outline numbers them. */
export function newLesson(form: StructureForm): LessonForm {
  const keys = new Set(allLessons(form).map((lesson) => lesson.key));
  let index = allLessons(form).length + 1;
  while (keys.has(`lesson-${index}`)) index += 1;
  return { key: `lesson-${index}`, title: '', purpose: '', intents: ['EXPLAIN'], outcomes: '' };
}

export function emptyForm(): StructureForm {
  const form: StructureForm = { title: '', audience: '', language: '', description: '', phases: [] };
  return { ...form, phases: [{ title: '', lessons: [newLesson(form)] }] };
}

export function formOf(draft: TeacherSyllabusDraft): StructureForm {
  return {
    title: draft.title, audience: draft.audience ?? '', language: draft.language ?? '', description: draft.description ?? '',
    phases: draft.phases.map((phase) => ({
      title: phase.title,
      lessons: phase.lessons.map((lesson) => ({
        key: lesson.key, title: lesson.title, purpose: lesson.purpose, intents: [...lesson.planned_intents],
        outcomes: lesson.outcomes.join('\n'),
      })),
    })),
  };
}

const lines = (text: string) => text.split('\n').map((line) => line.trim()).filter(Boolean);
const optional = (text: string) => text.trim() || null;

/** The structure as the API takes it: the teacher's text trimmed, one outcome per non-empty line. */
export function draftOf(form: StructureForm): TeacherSyllabusDraft {
  return {
    kind: 'TEACHER_SYLLABUS', title: form.title.trim(), audience: optional(form.audience),
    language: optional(form.language), description: optional(form.description),
    phases: form.phases.map((phase) => ({
      title: phase.title.trim(),
      lessons: phase.lessons.map((lesson) => ({
        key: lesson.key, title: lesson.title.trim(), purpose: lesson.purpose.trim(),
        planned_intents: INTENTS.filter((intent) => lesson.intents.includes(intent)), outcomes: lines(lesson.outcomes),
      })),
    })),
  };
}

/** What a lesson lacks before it is sent. */
export function lessonProblems(lesson: LessonForm) {
  return {
    title: !lesson.title.trim(),
    purpose: !lesson.purpose.trim(),
    intents: lesson.intents.length === 0,
    outcomes: lines(lesson.outcomes).length === 0,
  };
}

/** Whether the form can be sent: a title, and every phase named with at least one complete lesson. */
export function complete(form: StructureForm): boolean {
  return Boolean(form.title.trim()) && form.phases.length > 0 && form.phases.every((phase) => phase.title.trim()
    && phase.lessons.length > 0 && phase.lessons.every((lesson) => !Object.values(lessonProblems(lesson)).some(Boolean)));
}

/** `items` with the one at `index` moved by `offset`; unchanged at either end. */
export function moved<T>(items: T[], index: number, offset: number): T[] {
  const target = index + offset;
  if (target < 0 || target >= items.length) return items;
  const result = [...items];
  const [item] = result.splice(index, 1);
  result.splice(target, 0, item!);
  return result;
}

/** The value of one compared field as lines of text; activities stay codes, which the page translates. */
export function fieldLines(lesson: Lesson, phase: string, field: LessonField): string[] {
  switch (field) {
    case 'title': return [lesson.title];
    case 'purpose': return [lesson.purpose];
    case 'planned_intents': return lesson.planned_intents;
    case 'outcomes': return lesson.outcomes;
    case 'phase': return [phase];
  }
}

const refs = (value: JsonValue | undefined) =>
  (Array.isArray(value) ? value : []).filter((v): v is Record<string, JsonValue> =>
    typeof v === 'object' && v !== null && !Array.isArray(v));

const SYLLABUS = /^teacher-syllabus-[0-9a-f]+:syllabus$/;

/** Whether a proposal proposes the teacher's course structure: one of its records is that payload. */
export function isStructureProposal(proposal: Entity): boolean {
  return refs(proposal.fields.candidateDefinitions).some((ref) =>
    ref.type === 'Resource' && typeof ref.id === 'string' && SYLLABUS.test(ref.id));
}

export interface CourseStructure {
  /** The syllabus Resource, for a project's initialization. */
  syllabus: EntityRef;
  draft: TeacherSyllabusDraft;
  writtenBy: string;
  /** The applied proposal that carries it, which a revision names. */
  proposalId: string | null;
}

/** The teacher's structure whose outline is the design `designId`, among the course's records, or null. */
export function courseStructure(entities: Entity[], designId: string): CourseStructure | null {
  for (const entity of entities) {
    if (entity.type !== 'Resource' || !SYLLABUS.test(entity.id)) continue;
    let payload: unknown;
    try {
      payload = JSON.parse(String(entity.fields.contentOrLocator ?? ''));
    } catch {
      continue;
    }
    const found = payload as { format?: unknown; outline?: { id?: unknown }; draft?: TeacherSyllabusDraft; written_by?: unknown };
    if (found?.format !== 'teacher-syllabus' || found.outline?.id !== designId || !found.draft) continue;
    const proposal = entities.find((item) => item.type === 'ChangeProposal' && item.fields.status === 'APPLIED'
      && refs(item.fields.candidateDefinitions).some((ref) => ref.type === 'Resource' && ref.id === entity.id));
    return { syllabus: { type: 'Resource', id: entity.id, version: entity.version }, draft: found.draft,
      writtenBy: typeof found.written_by === 'string' ? found.written_by : '', proposalId: proposal?.id ?? null };
  }
  return null;
}
