// The sample's state chip and the trial mark.
import { Badge } from '@mantine/core';
import { useTranslation } from 'react-i18next';

const STATE_COLOURS: Record<string, string> = {
  new: 'gray',
  in_lab: 'oxford',
  testing: 'sand',
  checking: 'clay',
  issued: 'green',
};

export function SampleStateBadge({ state }: { state: string }) {
  const { t } = useTranslation();
  return (
    <Badge color={STATE_COLOURS[state] ?? 'gray'} variant="light" tt="none">
      {t(`samples.states.${state}`)}
    </Badge>
  );
}

export function SampleTrialBadge() {
  const { t } = useTranslation();
  return (
    <Badge color="sand" variant="outline" tt="none">
      {t('samples.trial')}
    </Badge>
  );
}
