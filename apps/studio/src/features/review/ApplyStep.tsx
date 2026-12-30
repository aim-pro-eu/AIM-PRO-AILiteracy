import { Button } from '@alm/ui';
import { useTranslation } from 'react-i18next';

export interface ApplyStepProps {
  busy: boolean;
  ready: boolean;
  onApply(): void;
}

/** Apply an approved proposal: a step of its own, after the approval. */
export function ApplyStep({ busy, ready, onApply }: ApplyStepProps) {
  const { t } = useTranslation();
  return (
    <section aria-labelledby="review-apply">
      <h2 id="review-apply">{t('review.apply.heading')}</h2>
      <p>{t('review.apply.intro')}</p>
      {!ready ? <p id="review-apply-waiting">{t('review.apply.waitingContent')}</p> : null}
      <Button busy={busy} disabled={!ready} aria-describedby={!ready ? 'review-apply-waiting' : undefined}
        onClick={onApply}>{t('review.apply.submit')}</Button>
    </section>
  );
}
