// The compaction badges: the request's state, the site result and the trial mark.
import { Badge } from '@mantine/core';
import { useTranslation } from 'react-i18next';

const STATE_COLOURS: Record<string, string> = {
  new: 'sand',
  paid: 'oxford',
  assigned: 'oxford',
  review: 'sand',
  decided: 'sand',
  approved: 'green',
};

const RESULT_COLOURS: Record<string, string> = { pass: 'green', fail: 'clay', incomplete: 'sand' };

export function StateBadge({ state }: { state: string }) {
  const { t } = useTranslation();
  return (
    <Badge color={STATE_COLOURS[state] ?? 'gray'} variant="light" tt="none">
      {t(`compaction.states.${state}`)}
    </Badge>
  );
}

export function ResultBadge({ result }: { result: string }) {
  const { t } = useTranslation();
  if (!result) return null;
  return (
    <Badge color={RESULT_COLOURS[result] ?? 'gray'} variant="filled" tt="none">
      {t(`compaction.results.${result}`)}
    </Badge>
  );
}

export function PassBadge({ passed }: { passed: boolean | null }) {
  if (passed === null) return null;
  return (
    <Badge color={passed ? 'green' : 'clay'} variant="filled" tt="none" dir="ltr">
      {passed ? 'PASS' : 'FAIL'}
    </Badge>
  );
}

export function TrialBadge() {
  const { t } = useTranslation();
  return (
    <Badge color="clay" variant="outline" tt="none">
      {t('compaction.trial')}
    </Badge>
  );
}
