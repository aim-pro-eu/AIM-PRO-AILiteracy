import { useTranslation } from 'react-i18next';

/** The helps a learner may ask from an activity page (D45): ALM roles, in this order. */
export const HELPS = ['SOCRATIC', 'TEACHER'] as const;
export type Help = (typeof HELPS)[number];

/** The helps on an activity in words: both, one of them, or none. */
export function useHelpNames() {
  const { t } = useTranslation();
  return (helps: readonly string[]) => {
    const coach = helps.includes('SOCRATIC');
    const teacher = helps.includes('TEACHER');
    if (coach && teacher) return t('help.both');
    if (coach) return t('help.coach');
    if (teacher) return t('help.teacher');
    return t('help.none');
  };
}
