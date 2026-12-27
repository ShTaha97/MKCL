// P0-T06 acceptance tests for report status badges (written first, by Opus).
// Arabic labels are verbatim from PROJECT_SUMMARY.md §4.2 and must never be reworded (D-007).
import { screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';

import { setLanguage } from '@/i18n';
import { ReportStatusBadge, type ReportStatus } from '@/shared/ReportStatusBadge';
import { renderApp } from '@/test/render';

const ARABIC: Record<ReportStatus, string> = {
  0: 'جديد',
  1: 'قيد التنفيذ',
  2: 'منجز',
  3: 'تم رفع التقرير',
  4: 'تم رفض التقرير',
  5: 'منتهي',
  6: 'تم حذفه',
  7: 'بانتظار الموافقة النهائية',
};

const ENGLISH: Record<ReportStatus, string> = {
  0: 'New (imported)',
  1: 'In progress',
  2: 'Done (imported)',
  3: 'Report uploaded',
  4: 'Rejected',
  5: 'Finished',
  6: 'Deleted',
  7: 'Awaiting final approval',
};

const CODES = [0, 1, 2, 3, 4, 5, 6, 7] as const;

afterEach(async () => {
  await setLanguage('ar');
});

describe('ReportStatusBadge', () => {
  it.each(CODES)('shows the verbatim Arabic label for status %i', (code) => {
    renderApp(<ReportStatusBadge status={code} />);

    expect(screen.getByText(ARABIC[code])).toBeInTheDocument();
  });

  it.each(CODES)('shows the English label for status %i', async (code) => {
    await setLanguage('en');

    renderApp(<ReportStatusBadge status={code} />);

    expect(screen.getByText(ENGLISH[code])).toBeInTheDocument();
  });

  it('exposes the status code for tests and styling, not only colour', () => {
    renderApp(<ReportStatusBadge status={7} />);

    expect(screen.getByText(ARABIC[7]).closest('[data-status]')).toHaveAttribute(
      'data-status',
      '7',
    );
  });

  it('gives each active status its own colour', () => {
    const { container } = renderApp(
      <>
        {([1, 3, 4, 5, 7] as const).map((code) => (
          <ReportStatusBadge key={code} status={code} />
        ))}
      </>,
    );

    const colours = [...container.querySelectorAll('[data-status]')].map(
      (el) => el.getAttribute('data-color') ?? '',
    );
    expect(new Set(colours).size).toBe(5);
    expect(colours).not.toContain('');
  });
});
