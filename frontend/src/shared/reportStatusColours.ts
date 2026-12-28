import type { ReportStatus } from '@/shared/ReportStatusBadge';

// Colour families from docs/design-system.md §2. The label always carries the meaning too.
export const STATUS_COLOURS: Record<
  ReportStatus,
  'gray' | 'oxford' | 'teal' | 'clay' | 'green' | 'sand'
> = {
  0: 'gray',
  1: 'oxford',
  2: 'gray',
  3: 'teal',
  4: 'clay',
  5: 'green',
  6: 'gray',
  7: 'sand',
};
