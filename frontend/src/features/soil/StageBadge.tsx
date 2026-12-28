import { Badge } from '@mantine/core';
import { useTranslation } from 'react-i18next';

/** Field stages (3–4) in sand, office stages in blue, delivered in green. */
function colour(stage: number, delivered: boolean): string {
  if (delivered) return 'green';
  if (stage === 3 || stage === 4) return 'sand';
  return 'oxford';
}

export function StageBadge({ stage, delivered = false }: { stage: number; delivered?: boolean }) {
  const { t } = useTranslation();
  return (
    <Badge color={colour(stage, delivered)} variant="light" tt="none">
      {delivered ? t('soil.delivered') : `${String(stage)}. ${t(`soil.stages.${String(stage)}`)}`}
    </Badge>
  );
}

export function TrialBadge() {
  const { t } = useTranslation();
  return (
    <Badge color="sand" variant="outline" tt="none">
      {t('soil.trial')}
    </Badge>
  );
}
