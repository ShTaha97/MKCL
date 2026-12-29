// P8: the distributor's board: days and technician lanes, the suggestions, assigning, moving
// a request to today with a reason, urgent, the summary confirmation and the decisions waiting.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import { board, detail, DISTRIBUTOR, page, receipt, receiptsApi, visit } from './receiptsFixtures';

vi.setConfig({ testTimeout: 30_000 });

let api: FakeApi;

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date(2026, 11, 29, 9, 0));
  api = new FakeApi();
  api.install();
  receiptsApi(api, DISTRIBUTOR);
  api.on('GET /api/v1/receipts/', () => json(200, page([])));
});

afterEach(async () => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  sessionStorage.clear();
  await setLanguage('ar');
});

const ROWS = [
  receipt({ suggested: 7, suggested_name: 'فني تجريبي 1' }),
  receipt({
    id: 22,
    letter_number: 'TEST-502',
    client_name: 'عميل ثان',
    urgent: true,
    visit_date: '2026-12-28',
    summary_confirmed: false,
  }),
  receipt({
    id: 23,
    letter_number: 'TEST-503',
    client_name: 'عميل ثالث',
    state: 'assigned',
    technician: 8,
    technician_name: 'فني تجريبي 2',
    exception_reason: 'العميل مستعجل',
  }),
];

describe('distribution board', () => {
  it('lays out the day by technician and applies the suggestions', async () => {
    api.on('GET /api/v1/receipts/board/', () => json(200, board(ROWS)));
    api.on('POST /api/v1/receipts/board/apply/', () => json(200, { assigned: 1 }));
    goto('/receipts/board');
    renderApp(<App />);
    const u = userEvent.setup();
    const today = within(await screen.findByRole('region', { name: /^اليوم/ }));
    const free = within(today.getByRole('region', { name: 'غير موزع' }));
    expect(free.getByText('الاستلامات: 2')).toBeInTheDocument();
    const first = within(free.getByRole('listitem', { name: 'TEST-501 — سالم التجريبي' }));
    expect(first.getByText('مقترح: فني تجريبي 1')).toBeInTheDocument();
    const second = within(free.getByRole('listitem', { name: 'TEST-502 — عميل ثان' }));
    expect(second.getByText('متأخر')).toBeInTheDocument();
    expect(second.getByText('بانتظار تأكيد الملخص')).toBeInTheDocument();
    // Urgent first.
    expect(free.getAllByRole('listitem')[0]).toHaveAccessibleName('TEST-502 — عميل ثان');
    const lane = within(today.getByRole('region', { name: 'فني تجريبي 2' }));
    expect(lane.getByText('استثناء: العميل مستعجل')).toBeInTheDocument();
    expect(
      within(today.getByRole('region', { name: 'فني تجريبي 1' })).getByText('لا استلامات.'),
    ).toBeInTheDocument();
    expect(screen.getByRole('region', { name: /^بكرا/ })).toHaveTextContent('لا توجد استلامات.');
    expect(screen.getByText(/جهّز النظام توزيعًا مقترحًا/)).toBeInTheDocument();

    await u.click(screen.getByRole('button', { name: 'تطبيق كل الاقتراحات (1)' }));
    expect(await screen.findByText('وُزّع 1 استلام حسب الاقتراح.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/receipts/board/apply/')[0]?.body).toEqual({});
  });

  it('assigns, confirms, reschedules, marks urgent and moves a request to today', async () => {
    const later = receipt({ id: 24, letter_number: 'TEST-504', visit_date: '2026-12-30' });
    api.on('GET /api/v1/receipts/board/', () => {
      const data = board(ROWS);
      data.days[1] = {
        day: '2026-12-30',
        receipts: [{ suggested: null, suggested_name: '', ...later }],
      };
      return json(200, data);
    });
    api.on('POST /api/v1/receipts/21/assign/', () => json(200, detail()));
    api.on('POST /api/v1/receipts/22/confirm-summary/', () => json(200, detail()));
    api.on('POST /api/v1/receipts/23/schedule/', () => json(200, detail()));
    api.on('POST /api/v1/receipts/22/schedule/', () => json(200, detail()));
    api.on('POST /api/v1/receipts/24/schedule/', () => json(200, detail()));
    api.on('POST /api/v1/receipts/23/assign/', () =>
      json(409, { code: 'receipt_wrong_state', detail: 'x' }),
    );
    goto('/receipts/board');
    renderApp(<App />);
    const u = userEvent.setup();

    await u.click(await screen.findByRole('combobox', { name: 'الفني: TEST-501' }));
    await u.click(await screen.findByRole('option', { name: 'فني تجريبي 2' }));
    expect(await screen.findByText('حُفظ التغيير.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/receipts/21/assign/')[0]?.body).toEqual({ technician: 8 });

    await u.click(screen.getByRole('button', { name: 'تأكيد الملخص' }));
    await waitFor(() =>
      expect(api.called('POST /api/v1/receipts/22/confirm-summary/')).toHaveLength(1),
    );

    await u.click(screen.getByRole('button', { name: 'مستعجل: TEST-503' }));
    await waitFor(() =>
      expect(api.called('POST /api/v1/receipts/23/schedule/')[0]?.body).toEqual({ urgent: true }),
    );
    await u.click(screen.getByRole('button', { name: 'إلغاء الاستعجال: TEST-502' }));
    await waitFor(() =>
      expect(api.called('POST /api/v1/receipts/22/schedule/')[0]?.body).toEqual({ urgent: false }),
    );

    await u.click(screen.getByRole('combobox', { name: 'اليوم: TEST-503' }));
    await u.click(await screen.findByRole('option', { name: '2026-12-31' }));
    await waitFor(() =>
      expect(api.called('POST /api/v1/receipts/23/schedule/')[1]?.body).toEqual({
        day: '2026-12-31',
      }),
    );

    // A refusal shows at the top.
    await u.click(screen.getByRole('combobox', { name: 'الفني: TEST-503' }));
    await u.click(await screen.findByRole('option', { name: 'فني تجريبي 1' }));
    expect(await screen.findByRole('alert')).toBeInTheDocument();

    // Tomorrow's request to today needs a reason.
    await u.click(screen.getByRole('button', { name: 'استثناء — اليوم: TEST-504' }));
    const dialog = within(
      await screen.findByRole('dialog', { name: 'استثناء — نقل TEST-504 لليوم' }),
    );
    await u.click(dialog.getByRole('button', { name: 'نقل لليوم' }));
    expect(await dialog.findByText('هذا الحقل مطلوب.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/receipts/24/schedule/')).toHaveLength(0);
    await u.type(dialog.getByRole('textbox', { name: 'سبب الاستثناء' }), 'العميل مستعجل');
    await u.click(dialog.getByRole('button', { name: 'نقل لليوم' }));
    await waitFor(() =>
      expect(api.called('POST /api/v1/receipts/24/schedule/')[0]?.body).toEqual({
        today_reason: 'العميل مستعجل',
      }),
    );
  });

  it('lists the visits waiting for a decision and opens the decision', async () => {
    api.on('GET /api/v1/receipts/board/', () =>
      json(200, {
        today: '2026-12-29',
        technicians: [],
        days: [{ day: '2026-12-29', receipts: [] }],
      }),
    );
    api.on('GET /api/v1/receipts/', () =>
      json(
        200,
        page([
          receipt({
            id: 25,
            letter_number: 'TEST-505',
            state: 'visited',
            comparison: 'bad',
            danger: true,
          }),
        ]),
      ),
    );
    api.on('GET /api/v1/receipts/25/', () =>
      json(
        200,
        detail({
          id: 25,
          letter_number: 'TEST-505',
          state: 'visited',
          comparison: 'bad',
          danger: true,
          visit: visit({ bottom: 'fill' }),
        }),
      ),
    );
    goto('/receipts/board');
    renderApp(<App />);
    const u = userEvent.setup();
    expect(await screen.findByText(/لا يوجد فنيو استلام/)).toBeInTheDocument();
    const waiting = within(
      (await screen.findByRole('heading', { name: 'بانتظار قرارك (1)' })).closest(
        'section',
      ) as HTMLElement,
    );
    expect(waiting.getByText('القاع دفان أو مخلفات')).toBeInTheDocument();
    await u.click(waiting.getByRole('button', { name: 'القرار' }));
    const dialog = within(await screen.findByRole('dialog', { name: 'قرار المهندس — TEST-505' }));
    expect(dialog.getByText(/القاع دفان أو مخلفات — «لا مانع» هنا يحتاج سببًا/)).toBeInTheDocument();
    await u.click(dialog.getByRole('button', { name: 'إلغاء' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });
});
