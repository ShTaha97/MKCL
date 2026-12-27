import { Badge } from '@mantine/core';
import { useTranslation } from 'react-i18next';

export type ReportStatus = 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7;

// Colour families from docs/design-system.md §2. The label always carries the meaning too.
const COLOURS: Record<ReportStatus, 'gray' | 'oxford' | 'teal' | 'clay' | 'green' | 'sand'> = {
  0: 'gray',
  1: 'oxford',
  2: 'gray',
  3: 'teal',
  4: 'clay',
  5: 'green',
  6: 'gray',
  7: 'sand',
};

export function ReportStatusBadge({ status }: { status: ReportStatus }) {
  const { t } = useTranslation();
  const color = COLOURS[status];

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
