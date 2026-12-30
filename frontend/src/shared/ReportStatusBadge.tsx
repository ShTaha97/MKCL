import { Badge } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import { STATUS_COLOURS } from '@/shared/reportStatusColours';

export type ReportStatus = 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7;

export function ReportStatusBadge({ status }: { status: ReportStatus }) {
  const { t } = useTranslation();
  const color = STATUS_COLOURS[status];

  return (
    <Badge
      color={color}
      variant="light"
      size="lg"
      radius={4}
      tt="none"
      fw={500}
      td={status === 6 ? 'line-through' : undefined}
      // Never truncate a status label.
      miw="max-content"
      data-status={status}
      data-color={color}
    >
      {t(`report.status.${String(status)}`)}
    </Badge>
  );
}
