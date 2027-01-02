import { Button, StatusMessage } from '@alm/ui';
import { useEffect, useId, useRef, useState } from 'react';
import type { ChangeEvent, FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';

import { useBuildServices } from '../course-build/BuildServices';
import { Field, TextInput, describedBy, useStep } from '../course-build/parts';
import { coursePath, proposalPath } from '../review/paths';
import { useCsrfToken, useReviewServices } from '../review/ReviewServices';
import { INTENT_KEYS } from '../review/SyllabusView';
import { INTENTS, complete, draftOf, emptyForm, formOf, lessonProblems, moved, newLesson } from './structure';
import type { LessonForm, PhaseForm, StructureForm } from './structure';

function LessonEditor({ lesson, number, count, shown, onChange, onMove, onRemove }: {
  lesson: LessonForm; number: number; count: number; shown: boolean;
  onChange(lesson: LessonForm): void; onMove(offset: number): void; onRemove(): void;
}) {
  const { t } = useTranslation();
  const id = useId();
  const problems = lessonProblems(lesson);
  const required = (problem: boolean) => (shown && problem ? t('structure.required') : null);
  return (
    <fieldset className="alm-fieldset" data-testid="structure-lesson">
      <legend>{t('structure.lesson', { number: String(number), title: lesson.title })}</legend>
      <Field id={`${id}-title`} label={t('structure.field.title')} error={required(problems.title)}>
        <TextInput id={`${id}-title`} value={lesson.title} invalid={shown && problems.title} hint={false}
          onChange={(title) => onChange({ ...lesson, title })} />
      </Field>
      <Field id={`${id}-purpose`} label={t('structure.field.purpose')} hint={t('structure.purposeHint')}
        error={required(problems.purpose)}>
        <textarea id={`${id}-purpose`} className="alm-input" rows={2} value={lesson.purpose}
          aria-invalid={shown && problems.purpose} aria-describedby={describedBy(`${id}-purpose`, true, shown && problems.purpose)}
          onChange={(event) => onChange({ ...lesson, purpose: event.target.value })} />
      </Field>
      <fieldset className="alm-fieldset">
        <legend>{t('structure.field.intents')}</legend>
        {shown && problems.intents ? <p className="alm-field-error">{t('structure.chooseOne')}</p> : null}
        {INTENTS.map((intent) => (
          <label key={intent} className="alm-choice">
            <input type="checkbox" checked={lesson.intents.includes(intent)}
              onChange={(event) => onChange({ ...lesson, intents: event.target.checked
                ? INTENTS.filter((item) => item === intent || lesson.intents.includes(item))
                : lesson.intents.filter((item) => item !== intent) })} />
            {t(INTENT_KEYS[intent])}
          </label>
        ))}
      </fieldset>
      <Field id={`${id}-outcomes`} label={t('structure.field.outcomes')} hint={t('structure.outcomesHint')}
        error={required(problems.outcomes)}>
        <textarea id={`${id}-outcomes`} className="alm-input" rows={3} value={lesson.outcomes}
          aria-invalid={shown && problems.outcomes}
          aria-describedby={describedBy(`${id}-outcomes`, true, shown && problems.outcomes)}
          onChange={(event) => onChange({ ...lesson, outcomes: event.target.value })} />
      </Field>
      <div className="alm-actions">
        <Button variant="secondary" type="button" disabled={number === 1} onClick={() => onMove(-1)}>
          {t('structure.up')}
        </Button>
        <Button variant="secondary" type="button" disabled={number === count} onClick={() => onMove(1)}>
          {t('structure.down')}
        </Button>
        <Button variant="secondary" type="button" disabled={count === 1} onClick={onRemove}>
          {t('structure.removeLesson')}
        </Button>
      </div>
    </fieldset>
  );
}

function PhaseEditor({ form, phase, number, count, shown, onChange, onMove, onRemove }: {
  form: StructureForm; phase: PhaseForm; number: number; count: number; shown: boolean;
  onChange(phase: PhaseForm): void; onMove(offset: number): void; onRemove(): void;
}) {
  const { t } = useTranslation();
  const id = useId();
  const setLessons = (lessons: LessonForm[]) => onChange({ ...phase, lessons });
  return (
    <fieldset className="alm-fieldset" data-testid="structure-phase">
      <legend>{t('structure.phase', { number: String(number), title: phase.title })}</legend>
      <Field id={`${id}-title`} label={t('structure.field.phaseTitle')}
        error={shown && !phase.title.trim() ? t('structure.required') : null}>
        <TextInput id={`${id}-title`} value={phase.title} invalid={shown && !phase.title.trim()} hint={false}
          onChange={(title) => onChange({ ...phase, title })} />
      </Field>
      {phase.lessons.map((lesson, index) => (
        <LessonEditor key={lesson.key} lesson={lesson} number={index + 1} count={phase.lessons.length} shown={shown}
          onChange={(changed) => setLessons(phase.lessons.map((item, at) => (at === index ? changed : item)))}
          onMove={(offset) => setLessons(moved(phase.lessons, index, offset))}
          onRemove={() => setLessons(phase.lessons.filter((_, at) => at !== index))} />
      ))}
      <div className="alm-actions">
        <Button variant="secondary" type="button" onClick={() => setLessons([...phase.lessons, newLesson(form)])}>
          {t('structure.addLesson')}
        </Button>
        <Button variant="secondary" type="button" disabled={number === 1} onClick={() => onMove(-1)}>
          {t('structure.phaseUp')}
        </Button>
        <Button variant="secondary" type="button" disabled={number === count} onClick={() => onMove(1)}>
          {t('structure.phaseDown')}
        </Button>
        <Button variant="secondary" type="button" disabled={count === 1} onClick={onRemove}>
          {t('structure.removePhase')}
        </Button>
      </div>
    </fieldset>
  );
}

/** The teacher's outline, pasted or read from a file, turned into the form by the API without a model. */
function OutlineImport({ contextId, onRead }: { contextId: string; onRead(form: StructureForm): void }) {
  const { t } = useTranslation();
  const id = useId();
  const { api } = useReviewServices();
  const csrfToken = useCsrfToken();
  const { busy, notice, run } = useStep();
  const [text, setText] = useState('');
  const readFile = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (file) void file.text().then(setText);
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!text.trim()) return;
    void run(async () => {
      onRead(formOf(await api.readOutline(contextId, csrfToken, text)));
      return { tone: 'info', text: t('structure.import.read') };
    });
  };
  return (
    <section aria-labelledby="structure-import">
      <h2 id="structure-import">{t('structure.import.heading')}</h2>
      <p>{t('structure.import.intro')}</p>
      <form className="alm-form" noValidate onSubmit={submit}>
        <Field id={`${id}-file`} label={t('structure.import.file')}>
          <input id={`${id}-file`} type="file" accept=".md,.txt,text/markdown,text/plain" onChange={readFile} />
        </Field>
        <Field id={`${id}-text`} label={t('structure.import.text')}>
          <textarea id={`${id}-text`} className="alm-input" rows={8} value={text}
            onChange={(event) => setText(event.target.value)} />
        </Field>
        <Button type="submit" variant="secondary" busy={busy} disabled={!text.trim()}>{t('structure.import.submit')}</Button>
        {notice ? <StatusMessage tone={notice.tone}>{notice.text}</StatusMessage> : null}
      </form>
    </section>
  );
}

function Editor({ contextId, initial, revises }: { contextId: string; initial: StructureForm; revises: string | null }) {
  const { t } = useTranslation();
  const id = useId();
  const navigate = useNavigate();
  const { api } = useReviewServices();
  const { newRequestId } = useBuildServices();
  const csrfToken = useCsrfToken();
  const { busy, notice, run } = useStep();
  const [form, setForm] = useState<StructureForm>(initial);
  const [shown, setShown] = useState(false);
  // The same structure sent again (after a lost answer) reuses its request id, so the API replays it.
  const sent = useRef<{ payload: string; requestId: string } | null>(null);
  const setPhases = (phases: PhaseForm[]) => setForm({ ...form, phases });
  const text = (name: 'audience' | 'language' | 'description') => (value: string) => setForm({ ...form, [name]: value });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    setShown(true);
    if (!complete(form)) return;
    const draft = draftOf(form);
    const payload = JSON.stringify([draft, revises]);
    if (sent.current?.payload !== payload) sent.current = { payload, requestId: newRequestId() };
    const { requestId } = sent.current;
    void run(async () => {
      const proposal = await api.proposeStructure(contextId, csrfToken, { requestId, draft, revises });
      void navigate(proposalPath(contextId, proposal.id));
      return null;
    });
  };

  return (
    <>
      <OutlineImport contextId={contextId} onRead={(read) => {
        setForm(read);
        setShown(false);
      }} />
      <section aria-labelledby="structure-form">
        <h2 id="structure-form">{t('structure.form.heading')}</h2>
        <form className="alm-form" noValidate onSubmit={submit}>
          <Field id={`${id}-title`} label={t('structure.field.courseTitle')}
            error={shown && !form.title.trim() ? t('structure.required') : null}>
            <TextInput id={`${id}-title`} value={form.title} invalid={shown && !form.title.trim()} hint={false}
              onChange={(title) => setForm({ ...form, title })} />
          </Field>
          <Field id={`${id}-audience`} label={t('structure.field.audience')}>
            <TextInput id={`${id}-audience`} value={form.audience} invalid={false} hint={false} onChange={text('audience')} />
          </Field>
          <Field id={`${id}-language`} label={t('structure.field.language')}>
            <TextInput id={`${id}-language`} value={form.language} invalid={false} hint={false} onChange={text('language')} />
          </Field>
          <Field id={`${id}-description`} label={t('structure.field.description')}>
            <textarea id={`${id}-description`} className="alm-input" rows={3} value={form.description}
              onChange={(event) => text('description')(event.target.value)} />
          </Field>
          {form.phases.map((phase, index) => (
            <PhaseEditor key={index} form={form} phase={phase} number={index + 1} count={form.phases.length}
              shown={shown}
              onChange={(changed) => setPhases(form.phases.map((item, at) => (at === index ? changed : item)))}
              onMove={(offset) => setPhases(moved(form.phases, index, offset))}
              onRemove={() => setPhases(form.phases.filter((_, at) => at !== index))} />
          ))}
          <Button variant="secondary" type="button"
            onClick={() => setPhases([...form.phases, { title: '', lessons: [newLesson(form)] }])}>
            {t('structure.addPhase')}
          </Button>
          <p className="alm-muted">{t('structure.checks')}</p>
          <Button type="submit" busy={busy}>{t('structure.submit')}</Button>
          {notice ? <StatusMessage tone={notice.tone}>{notice.text}</StatusMessage> : null}
        </form>
      </section>
    </>
  );
}

/**
 * The teacher writes the structure of their course, or reads it from their outline, and proposes it (S16). With
 * `from`, the page starts from that structure proposal, pending or applied, and the new proposal revises it.
 */
export function StructurePage({ contextId, from }: { contextId: string; from: string | null }) {
  const { t } = useTranslation();
  const { api } = useReviewServices();
  const [initial, setInitial] = useState<StructureForm | null | 'error'>(from === null ? emptyForm() : null);
  useEffect(() => {
    if (from === null) return undefined;
    let current = true;
    api.teacherSyllabusProposal(contextId, from).then(
      (view) => current && setInitial(formOf(view.syllabus.draft)), () => current && setInitial('error'));
    return () => {
      current = false;
    };
  }, [api, contextId, from]);
  return (
    <>
      <p><Link to={from === null ? coursePath(contextId) : proposalPath(contextId, from)}>{t('structure.back')}</Link></p>
      <h1>{t('structure.heading')}</h1>
      <p>{t(from === null ? 'structure.intro' : 'structure.introRevision')}</p>
      {initial === null ? <StatusMessage>{t('structure.loading')}</StatusMessage> : null}
      {initial === 'error' ? <StatusMessage tone="error">{t('structure.failed')}</StatusMessage> : null}
      {initial !== null && initial !== 'error' ? <Editor contextId={contextId} initial={initial} revises={from} /> : null}
    </>
  );
}
