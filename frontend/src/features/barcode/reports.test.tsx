// P3-T07: the dashboard, the report list with its filters, the export and bulk approval.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json, type FakeCall } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import { barcodeApi, ENGINEER, page, row } from './barcodeFixtures';

vi.setConfig({ testTimeout: 20_000 });

let api: FakeApi;

const ROWS = [
  row(),
  row({ id: 22, number: 'MGFD-17957', status: 1, has_file: false }),
  row({ id: 23, number: 'MGFD-17958', status: 5, confirmed_at: '2026-12-22T10:00:00+03:00' }),
];

beforeEach(() => {
  api = barcodeApi(new FakeApi());
  api.on('GET /api/v1/barcode/reports/', () => json(200, page(ROWS)));
  api.on('GET /api/v1/barcode/dashboard/', () =>
    json(200, {
      reports: 120,
      by_status: { '1': 30, '3': 12, '4': 3, '5': 70, '7': 5 },
      my_tasks: 8,
      customers: 40,
      projects: 55,
      users: 9,
    }),
  );
  api.on('GET /api/v1/master/projects/', () => json(200, page([])));
  api.on('GET /api/v1/master/offices/', () => json(200, page([])));
  api.install();
});

afterEach(async () => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
  await setLanguage('ar');
});

function lastList(): FakeCall | undefined {
  return api.called('GET /api/v1/barcode/reports/').at(-1);
}

describe('dashboard', () => {
  it('counts reports per status and links each count to the list', async () => {
    goto('/');
    renderApp(<App />);
    const tasks = await screen.findByRole('link', { name: /مهامي/ });
    expect(tasks).toHaveAttribute('href', '/barcode/reports?my_tasks=true');
    expect(within(tasks).getByText('8')).toBeInTheDocument();
    const awaiting = screen.getByRole('link', { name: /بانتظار الموافقة النهائية/ });
    expect(awaiting).toHaveAttribute('href', '/barcode/reports?status=7');
    expect(within(awaiting).getByText('5')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /منتهي/ })).toHaveAttribute(
      'href',
      '/barcode/reports?status=5',
    );
    expect(screen.getByText('أعضاء القسم')).toBeInTheDocument();
    expect(screen.getAllByRole('link', { name: 'إضافة تقرير' })).toHaveLength(2);
  });

  it('shows the section menu by permission', async () => {
    goto('/');
    renderApp(<App />);
    const menu = within(await screen.findByRole('navigation', { name: 'القائمة الرئيسية' }));
    expect(menu.getByRole('link', { name: 'التقارير' })).toHaveAttribute(
      'href',
      '/barcode/reports',
    );
    expect(menu.getByRole('link', { name: 'أنواع التقارير' })).toBeInTheDocument();
  });

  it('hides the types screen from an engineer', async () => {
    api = barcodeApi(new FakeApi(), ENGINEER);
    api.install();
    goto('/');
    renderApp(<App />);
    const menu = within(await screen.findByRole('navigation', { name: 'القائمة الرئيسية' }));
    expect(menu.getByRole('link', { name: 'إضافة تقرير' })).toBeInTheDocument();
    expect(menu.queryByRole('link', { name: 'أنواع التقارير' })).not.toBeInTheDocument();
  });
});

describe('report list', () => {
  it('lists reports with their exact status names', async () => {
    goto('/barcode/reports');
    renderApp(<App />);
    expect(await screen.findByRole('link', { name: 'MGFD-17956' })).toHaveAttribute(
      'href',
      '/barcode/reports/21',
    );
    const table = within(screen.getByRole('table'));
    expect(table.getByText('بانتظار الموافقة النهائية')).toBeInTheDocument();
    expect(table.getByText('قيد التنفيذ')).toBeInTheDocument();
    expect(table.getByText('منتهي')).toBeInTheDocument();
    expect(table.getAllByText('سالم التجريبي')).toHaveLength(3);
    expect(table.getAllByText('2026-12-20')).toHaveLength(3);
    expect(screen.getByText('عدد التقارير: 3')).toBeInTheDocument();
  });

  it('starts from the filter in the address', async () => {
    goto('/barcode/reports?status=7&my_tasks=true');
    renderApp(<App />);
    await screen.findByRole('link', { name: 'MGFD-17956' });
    expect(lastList()?.query.get('status')).toBe('7');
    expect(lastList()?.query.get('my_tasks')).toBe('true');
    expect(screen.getByRole('checkbox', { name: 'مهامي فقط' })).toBeChecked();
  });

  it('filters by status, type, person, dates and my tasks, and searches', async () => {
    goto('/barcode/reports');
    renderApp(<App />);
    await screen.findByRole('link', { name: 'MGFD-17956' });
    const u = userEvent.setup();

    await u.click(screen.getByRole('combobox', { name: 'الحالة' }));
    await u.click(await screen.findByRole('option', { name: 'تم رفض التقرير' }));
    await waitFor(() => expect(lastList()?.query.get('status')).toBe('4'));

    await u.click(screen.getByRole('combobox', { name: 'النوع' }));
    await u.click(await screen.findByRole('option', { name: 'تقرير فحص التربة التجريبي' }));
    await waitFor(() => expect(lastList()?.query.get('type')).toBe('5'));

    await u.click(screen.getByRole('combobox', { name: 'الموظف أو المشرف' }));
    await u.click(await screen.findByRole('option', { name: 'مشرف تجريبي' }));
    await waitFor(() => expect(lastList()?.query.get('person')).toBe('2'));

    await u.type(screen.getByLabelText('من تاريخ'), '2026-12-01');
    await waitFor(() => expect(lastList()?.query.get('created_from')).toBe('2026-12-01'));

    await u.click(screen.getByRole('checkbox', { name: 'مهامي فقط' }));
    await waitFor(() => expect(lastList()?.query.get('my_tasks')).toBe('true'));

    await u.type(screen.getByRole('searchbox', { name: 'بحث' }), '17956');
    await waitFor(() => expect(lastList()?.query.get('q')).toBe('17956'));

    const exportLink = screen.getByRole('link', { name: 'تصدير Excel' });
    const href = new URL(exportLink.getAttribute('href') ?? '', 'http://localhost');
    expect(href.pathname).toBe('/api/v1/barcode/reports/export/');
    expect(Object.fromEntries(href.searchParams)).toEqual({
      status: '4',
      type: '5',
      person: '2',
      created_from: '2026-12-01',
      my_tasks: 'true',
      q: '17956',
    });

    // Clearing a filter takes it out of the query.
    await u.click(screen.getByRole('checkbox', { name: 'مهامي فقط' }));
    await waitFor(() => expect(lastList()?.query.has('my_tasks')).toBe(false));
  });

  it('says when nothing matches', async () => {
    api.on('GET /api/v1/barcode/reports/', () => json(200, page([])));
    goto('/barcode/reports?status=6');
    renderApp(<App />);
    expect(await screen.findByText('لا توجد نتائج مطابقة.')).toBeInTheDocument();
  });

  it('pages through the register', async () => {
    api.on('GET /api/v1/barcode/reports/', () =>
      json(200, { ...page(ROWS), count: 120, next: '/api/v1/barcode/reports/?page=2' }),
    );
    goto('/barcode/reports');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'التالي' }));
    await waitFor(() => expect(lastList()?.query.get('page')).toBe('2'));
  });

  it('offers no bulk approval to people without final approval', async () => {
    api = barcodeApi(new FakeApi(), ENGINEER);
    api.on('GET /api/v1/barcode/reports/', () => json(200, page(ROWS)));
    api.install();
    goto('/barcode/reports');
    renderApp(<App />);
    await screen.findByRole('link', { name: 'MGFD-17956' });
    expect(screen.queryByRole('checkbox', { name: /تحديد/ })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /اعتماد نهائي/ })).not.toBeInTheDocument();
  });
});

describe('bulk final approval', () => {
  const job = (overrides: Record<string, unknown> = {}) => ({
    id: 9,
    action: 'approve',
    state: 'running',
    total: 1,
    done: 0,
    failed: 0,
    failures: [],
    created_by: { id: 1, display_name: 'موظف تجريبي' },
    created_at: '2026-12-28T10:00:00+03:00',
    started_at: '2026-12-28T10:00:01+03:00',
    finished_at: null,
    ...overrides,
  });

  it('starts a job for the selected reports and shows how it ended', async () => {
    let current = job();
    api.on('POST /api/v1/barcode/jobs/', () => json(201, job({ state: 'pending' })));
    api.on('GET /api/v1/barcode/jobs/9/', () => json(200, current));
    goto('/barcode/reports');
    renderApp(<App />);
    const u = userEvent.setup();

    // Only status 7 can be chosen.
    await u.click(await screen.findByRole('checkbox', { name: 'تحديد التقرير MGFD-17956' }));
    expect(
      screen.queryByRole('checkbox', { name: 'تحديد التقرير MGFD-17957' }),
    ).not.toBeInTheDocument();
    await u.click(screen.getByRole('button', { name: 'اعتماد نهائي للمحدد (1)' }));
    const dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('button', { name: 'اعتماد نهائي' }));

    expect(api.called('POST /api/v1/barcode/jobs/')[0]?.body).toEqual({
      action: 'approve',
      reports: [21],
    });
    expect(await screen.findByText('المهمة الجماعية قيد التنفيذ: 0 من 1')).toBeInTheDocument();
    expect(sessionStorage.getItem('mkcl.bulkJob')).toBe('9');

    current = job({
      state: 'done',
      failed: 1,
      failures: [{ report: 21, code: 'pdf_encrypted' }],
      finished_at: '2026-12-28T10:00:05+03:00',
    });
    const lists = api.called('GET /api/v1/barcode/reports/').length;
    await u.click(screen.getByRole('button', { name: 'تحديث الحالة' }));
    expect(await screen.findByText('انتهت المهمة الجماعية: 0 تم، 1 تعذّر')).toBeInTheDocument();
    expect(screen.getByText('التقرير ذو المعرّف 21: التقرير محمي بكلمة مرور')).toBeInTheDocument();
    // The list is read again once the job is done.
    await waitFor(() =>
      expect(api.called('GET /api/v1/barcode/reports/').length).toBeGreaterThan(lists),
    );

    await u.click(screen.getByRole('button', { name: 'إغلاق' }));
    expect(screen.queryByText(/انتهت المهمة/)).not.toBeInTheDocument();
    expect(sessionStorage.getItem('mkcl.bulkJob')).toBeNull();
  });

  it('selects every awaiting report on the page', async () => {
    goto('/barcode/reports');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(
      await screen.findByRole('checkbox', { name: 'تحديد كل التقارير المنتظرة في هذه الصفحة' }),
    );
    expect(screen.getByRole('checkbox', { name: 'تحديد التقرير MGFD-17956' })).toBeChecked();
    expect(screen.getByRole('button', { name: 'اعتماد نهائي للمحدد (1)' })).toBeEnabled();
  });

  it('polls only while the job runs, and stops when it is done', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      sessionStorage.setItem('mkcl.bulkJob', '9');
      let reads = 0;
      api.on('GET /api/v1/barcode/jobs/9/', () => {
        reads += 1;
        return json(200, reads < 2 ? job() : job({ state: 'done', done: 1 }));
      });
      goto('/barcode/reports');
      renderApp(<App />);
      expect(await screen.findByText('المهمة الجماعية قيد التنفيذ: 0 من 1')).toBeInTheDocument();
      await vi.advanceTimersByTimeAsync(3100);
      expect(await screen.findByText('انتهت المهمة الجماعية: 1 تم، 0 تعذّر')).toBeInTheDocument();
      await vi.advanceTimersByTimeAsync(3100);
      const settled = reads;
      await vi.advanceTimersByTimeAsync(10_000);
      expect(reads).toBe(settled);
    } finally {
      vi.useRealTimers();
    }
  });

  it('explains a job that cannot be read', async () => {
    sessionStorage.setItem('mkcl.bulkJob', '9');
    api.on('GET /api/v1/barcode/jobs/9/', () => json(404, { code: 'not_found', detail: '' }));
    goto('/barcode/reports');
    renderApp(<App />);
    expect(await screen.findByText('غير موجود')).toBeInTheDocument();
  });
});
