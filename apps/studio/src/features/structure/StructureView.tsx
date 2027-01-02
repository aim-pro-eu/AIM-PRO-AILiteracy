import { useTranslation } from 'react-i18next';

import type { TeacherSyllabusView } from '../review/reviewApi';
import { INTENT_KEYS } from '../review/SyllabusView';
import { fieldLines } from './structure';
import type { Intent, LessonField, LessonRow } from './structure';

const STATUS_KEYS = {
  ADDED: 'review.syllabus.status.added',
  REMOVED: 'review.syllabus.status.removed',
  CHANGED: 'review.syllabus.status.changed',
  UNCHANGED: 'review.syllabus.status.unchanged',
} as const satisfies Record<LessonRow['status'], string>;

const FIELD_KEYS = {
  title: 'structure.field.title',
  purpose: 'structure.field.purpose',
  planned_intents: 'structure.field.intents',
  outcomes: 'structure.field.outcomes',
  phase: 'structure.field.phase',
} as const satisfies Record<LessonField, string>;

function useIntents() {
  const { t } = useTranslation();
  return (intents: string[]) => intents.map((intent) => t(INTENT_KEYS[intent as Intent] ?? intent)).join(', ');
}

type Comparison = TeacherSyllabusView['compared_with_current'];

function FieldChange({ row, field, labels }: { row: LessonRow; field: LessonField; labels: [string, string] }) {
  const { t } = useTranslation();
  const intents = useIntents();
  const values = [fieldLines(row.before!, row.previous_phase ?? '', field), fieldLines(row.after!, row.phase, field)];
  const shown = (lines: string[]) => (field === 'planned_intents' ? [intents(lines)] : lines);
  return (
    <li>
      {t(FIELD_KEYS[field])}
      <div className="alm-compare">
        {values.map((lines, index) => (
          <div key={index}>
            <p className="alm-compare__label">{labels[index]}</p>
            {shown(lines).map((line, at) => <p key={at} className="alm-text">{line}</p>)}
          </div>
        ))}
      </div>
    </li>
  );
}

/** The lessons of two structures, paired by their key. */
function ComparisonList({ comparison, labels }: { comparison: Comparison; labels: [string, string] }) {
  const { t } = useTranslation();
  return (
    <>
      {comparison.title_changed ? <p>{t('structure.compare.titleChanged')}</p> : null}
      {comparison.audience_changed ? <p>{t('structure.compare.audienceChanged')}</p> : null}
      {comparison.order_changed ? <p>{t('structure.compare.orderChanged')}</p> : null}
      {comparison.phases_added.map((phase) => <p key={`+${phase}`}>{t('structure.compare.phaseAdded', { phase })}</p>)}
      {comparison.phases_removed.map((phase) => <p key={`-${phase}`}>{t('structure.compare.phaseRemoved', { phase })}</p>)}
      <ol className="alm-changes">
        {comparison.lessons.map((row) => (
          <li key={`${row.status}\u0000${row.key}`} data-status={row.status}>
            <span className="alm-badge">{t(STATUS_KEYS[row.status])}</span>
            {' '}{(row.after ?? row.before)!.title}
            {row.before && row.after && row.changed_fields.length > 0 ? (
              <ul>{row.changed_fields.map((field) => <FieldChange key={field} row={row} field={field} labels={labels} />)}</ul>
            ) : null}
          </li>
        ))}
      </ol>
    </>
  );
}

/** The teacher's structure in words, then compared with the structure it revises and with the course's one. */
export function StructureView({ view }: { view: TeacherSyllabusView }) {
  const { t } = useTranslation();
  const intents = useIntents();
  const { syllabus, refined } = view;
  const { draft } = syllabus;
  return (
    <>
      <section aria-labelledby="structure-lessons">
        <h2 id="structure-lessons">{t('structure.view.heading', { title: draft.title })}</h2>
        <p>{t('structure.view.writtenBy', { teacher: syllabus.written_by })}</p>
        {draft.audience ? <p>{t('structure.view.audience', { audience: draft.audience })}</p> : null}
        {draft.description ? <p className="alm-text">{draft.description}</p> : null}
        {draft.phases.map((phase, index) => (
          <div key={index}>
            <h3>{t('structure.phase', { number: String(index + 1), title: phase.title })}</h3>
            <ol>
              {phase.lessons.map((lesson) => (
                <li key={lesson.key} className="alm-card">
                  <h4>{lesson.title}</h4>
                  <p className="alm-text">{lesson.purpose}</p>
                  <p className="alm-muted">{t('structure.view.intents', { intents: intents(lesson.planned_intents) })}</p>
                  <ul>{lesson.outcomes.map((outcome) => <li key={outcome}>{outcome}</li>)}</ul>
                </li>
              ))}
            </ol>
          </div>
        ))}
      </section>

      {refined && view.compared_with_refined ? (
        <section aria-labelledby="structure-refined">
          <h2 id="structure-refined">{t('structure.compare.refinedHeading')}</h2>
          <p>{t('structure.compare.refinedBy', { responsible: refined.written_by, title: refined.draft.title })}</p>
          <ComparisonList comparison={view.compared_with_refined}
            labels={[t('review.syllabus.compare.previous'), t('review.syllabus.compare.this')]} />
        </section>
      ) : null}

      <section aria-labelledby="structure-current">
        <h2 id="structure-current">{t('structure.compare.currentHeading')}</h2>
        {view.course_design === 'TEACHER_SYLLABUS' && view.current
          ? <p>{t('structure.compare.current', { title: view.current.draft.title })}</p>
          : <p>{view.course_design === 'OTHER' ? t('structure.compare.otherDesign') : t('structure.compare.none')}</p>}
        <ComparisonList comparison={view.compared_with_current}
          labels={[t('review.syllabus.compare.now'), t('review.syllabus.compare.this')]} />
      </section>
    </>
  );
}
