// P8: final approval, the printed letter, the past projects, the morning card on «لوحة اليوم»
// and the request card on the soil project page.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { recommendations } from '@/features/soil/office/officeFixtures';
import { soilProject } from '@/features/soil/soilFixtures';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import {
  DISTRIBUTOR,
  EXECUTIVE,
  letter,
  page,
  past,
  receipt,
  receiptsApi,
  REGISTRAR,
} from './receiptsFixtures';
import { hijriDate } from './shared';

vi.setConfig({ testTimeout: 30_000 });

let api: FakeApi;

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date(2026, 11, 29, 9, 0));
  api = new FakeApi();
  api.install();
});

afterEach(async () => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  sessionStorage.clear();
  await setLanguage('ar');
});

describe('final approval', () => {
  it('lists the decided letters, approves one and returns another with a reason', async () => {
    receiptsApi(api, EXECUTIVE);
    let rows = [
      receipt({
        state: 'decided',
        decision: 'no_objection',
        decision_auto: true,
        comparison: 'match',
        difference: '0.00',
        technician_name: 'فني تجريبي 1',
      }),
      receipt({
        id: 22,
        letter_number: 'TEST-502',
        state: 'decided',
        decision: 'objection',
        comparison: 'shallow',
        difference: '-0.40',
        danger: true,
        pay_status: 'paid',
        is_paid: true,
      }),
    ];
    api.on('GET /api/v1/receipts/final/', () => json(200, rows));
    api.on('POST /api/v1/receipts/21/approve/', () => {
      rows = rows.filter((row) => row.id !== 21);
      return json(200, {});
    });
    api.on('POST /api/v1/receipts/22/return/', () => json(200, {}));
    goto('/receipts/final');
    renderApp(<App />);
    const u = userEvent.setup();
    expect(await screen.findByText('خطابات بانتظار الاعتماد: 2')).toBeInTheDocument();
    const first = within(screen.getByRole('listitem', { name: 'TEST-501' }));
    expect(first.getByText('مطابق — جهّزه النظام')).toBeInTheDocument();
    expect(first.getByText('غير مسدد')).toBeInTheDocument();
    expect(first.getByText('الخطاب يطلع مسودة حتى السداد.')).toBeInTheDocument();
    expect(first.getByText(/فني تجريبي 1/)).toBeInTheDocument();
    const second = within(screen.getByRole('listitem', { name: 'TEST-502' }));
    expect(second.getByText('يوجد مانع')).toBeInTheDocument();
    expect(second.getByText('مسدد')).toBeInTheDocument();
    expect(second.getByText('خطر')).toBeInTheDocument();

    await u.click(screen.getByRole('button', { name: 'إعادة للمهندس: TEST-502' }));
    const dialog = within(await screen.findByRole('dialog'));
    await u.type(dialog.getByRole('textbox', { name: 'السبب' }), 'راجع القراءات');
    await u.click(dialog.getByRole('button', { name: 'إعادة' }));
    expect(await screen.findByText('أُعيد TEST-502 للمهندس.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/receipts/22/return/')[0]?.body).toEqual({
      reason: 'راجع القراءات',
    });

    await u.click(screen.getByRole('button', { name: 'اعتماد وإصدار الخطاب: TEST-501' }));
    expect(await screen.findByText('اعتُمد خطاب TEST-501.')).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.queryByRole('listitem', { name: 'TEST-501' })).not.toBeInTheDocument(),
    );
  });

  it('says when nothing waits, and shows an approval refusal on the card', async () => {
    receiptsApi(api, EXECUTIVE);
    api.on('GET /api/v1/receipts/final/', () => json(200, []));
    goto('/receipts/final');
    renderApp(<App />);
    expect(await screen.findByText('لا توجد خطابات بانتظار الاعتماد.')).toBeInTheDocument();
  });

  it('shows the refusal of an approval', async () => {
    receiptsApi(api, EXECUTIVE);
    api.on('GET /api/v1/receipts/final/', () =>
      json(200, [receipt({ state: 'decided', decision: 'no_objection' })]),
    );
    api.on('POST /api/v1/receipts/21/approve/', () =>
      json(409, { code: 'receipt_wrong_state', detail: 'x' }),
    );
    goto('/receipts/final');
    renderApp(<App />);
    await userEvent
      .setup()
      .click(await screen.findByRole('button', { name: 'اعتماد وإصدار الخطاب: TEST-501' }));
    expect(await screen.findByRole('alert')).toBeInTheDocument();
  });
});

describe('letter', () => {
  it('prints the draft letter with its dates, text, signature and the draft watermark', async () => {
    receiptsApi(api, REGISTRAR);
    api.on('GET /api/v1/receipts/21/letter/', () => json(200, letter()));
    const print = vi.spyOn(window, 'print').mockImplementation(() => undefined);
    goto('/receipts/21/letter');
    renderApp(<App />);
    const u = userEvent.setup();
    const sheet = within(
      await screen.findByRole('article', { name: 'محضر استلام منسوب التأسيس TEST-501' }),
    );
    expect(sheet.getByText('2026-12-29')).toBeInTheDocument();
    expect(sheet.getByText(hijriDate('2026-12-29'))).toBeInTheDocument();
    expect(sheet.getByText('سالم التجريبي')).toBeInTheDocument();
    expect(sheet.getByText('نفيدكم بأن المنسوب مطابق.')).toBeInTheDocument();
    expect(sheet.getByText('مدير المختبر')).toBeInTheDocument();
    expect(sheet.getByText('0500000000')).toBeInTheDocument();
    expect(sheet.getByText('مـسـودة')).toBeInTheDocument();
    expect(sheet.queryByRole('img', { name: /باركود التحقق/ })).not.toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('مسودة — لم يسدد');
    await u.click(screen.getByRole('button', { name: 'طباعة / حفظ PDF' }));
    expect(print).toHaveBeenCalled();
  });

  it('prints the clean letter with its verification code', async () => {
    receiptsApi(api, REGISTRAR);
    api.on('GET /api/v1/receipts/21/letter/', () =>
      json(
        200,
        letter({
          watermark: '',
          status: 'approved',
          qr_url: 'https://example.test/mkcl-lab/v.php?n=abc',
          signatory_name: '',
          phones: '',
        }),
      ),
    );
    goto('/receipts/21/letter');
    renderApp(<App />);
    const qr = await screen.findByRole('img', { name: 'باركود التحقق TEST-501' });
    expect(qr.querySelector('path')?.getAttribute('d')).toMatch(/^M\d+ \d+h1v1h-1z/);
    expect(screen.queryByText('مـسـودة')).not.toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('معتمد');
  });

  it('marks a trial letter and gives an empty Hijri date for a bad day', async () => {
    expect(hijriDate('not-a-day')).toBe('');
    receiptsApi(api, REGISTRAR);
    api.on('GET /api/v1/receipts/21/letter/', () =>
      json(200, letter({ watermark: 'trial', is_trial: true, status: 'not_approved' })),
    );
    goto('/receipts/21/letter');
    renderApp(<App />);
    expect(await screen.findByText('تـجـريـبـي')).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('مسودة — لم يعتمد بعد');
  });
});

describe('past projects', () => {
  it('lists, searches, adds and edits the past summaries', async () => {
    receiptsApi(api, DISTRIBUTOR);
    api.on('GET /api/v1/receipts/past/', (call) =>
      json(200, call.query.get('q') === 'لا شيء' ? page([]) : page([past()])),
    );
    api.on('POST /api/v1/receipts/past/', () => json(201, past({ id: 4, mg: 'MG-1300' })));
    api.on('PATCH /api/v1/receipts/past/3/', () => json(200, past()));
    goto('/receipts/past');
    renderApp(<App />);
    const u = userEvent.setup();
    expect(await screen.findByText('عميل سابق تجريبي')).toBeInTheDocument();
    expect(screen.getByText('قطعة 12 — مخطط 99 — حي قباء')).toBeInTheDocument();
    expect(
      screen.getByText('منسوب التأسيس 2.00 م — التحمل 1.50 كجم/سم² — على تربة'),
    ).toBeInTheDocument();

    await u.click(screen.getByRole('button', { name: 'إضافة مشروع سابق' }));
    let dialog = within(await screen.findByRole('dialog', { name: 'مشروع سابق جديد' }));
    await u.type(dialog.getByRole('textbox', { name: 'رقم المشروع' }), 'MG-1300');
    await u.type(dialog.getByRole('textbox', { name: 'العميل' }), 'عميل جديد');
    await u.type(dialog.getByRole('textbox', { name: 'منسوب التأسيس (م)' }), '١٫٢');
    await u.type(dialog.getByRole('textbox', { name: 'التحمل (كجم/سم²)' }), '2');
    await u.click(dialog.getByRole('combobox', { name: 'التأسيس على' }));
    await u.click(await screen.findByRole('option', { name: 'صخر' }));
    await u.type(dialog.getByRole('textbox', { name: 'ملاحظات' }), 'من الأرشيف');
    await u.click(dialog.getByRole('button', { name: 'حفظ' }));
    expect(await screen.findByText('حُفظ ملخص MG-1300.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/receipts/past/')[0]?.body).toEqual({
      mg: 'MG-1300',
      client_name: 'عميل جديد',
      plot_number: '',
      plan: '',
      district: '',
      depth: '1.2',
      bearing: '2',
      street: '',
      note: 'من الأرشيف',
      base: 'rock',
    });

    await u.click(screen.getByRole('button', { name: 'تعديل MG-1200' }));
    dialog = within(await screen.findByRole('dialog', { name: 'تعديل MG-1200' }));
    expect(dialog.getByRole('textbox', { name: 'رقم المشروع' })).toHaveValue('MG-1200');
    await u.click(dialog.getByRole('button', { name: 'حفظ' }));
    await waitFor(() => expect(api.called('PATCH /api/v1/receipts/past/3/')).toHaveLength(1));

    await u.type(screen.getByRole('searchbox'), 'لا شيء');
    expect(await screen.findByText('لا توجد نتائج مطابقة.')).toBeInTheDocument();
  });

  it('is read-only for a registrar and says when there are none', async () => {
    receiptsApi(api, REGISTRAR);
    api.on('GET /api/v1/receipts/past/', () => json(200, page([])));
    goto('/receipts/past');
    renderApp(<App />);
    expect(await screen.findByText('لا توجد مشاريع سابقة بعد.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'إضافة مشروع سابق' })).not.toBeInTheDocument();
  });
});

describe('morning card', () => {
  it('shows today’s counts and links the distributor to the board', async () => {
    receiptsApi(api, DISTRIBUTOR);
    api.on('GET /api/v1/lab/today/', () =>
      json(200, {
        alerts: [],
        my_tasks: [],
        team_tasks: null,
        cards: [
          {
            kind: 'receipts.morning',
            data: { today: 4, waiting_decision: 1, unassigned: 0, late: 2, waiting_final: 3 },
          },
        ],
      }),
    );
    goto('/');
    renderApp(<App />);
    const card = within(
      (await screen.findByRole('link', { name: 'استلامات اليوم' })).closest(
        'section',
      ) as HTMLElement,
    );
    expect(card.getByRole('link', { name: 'استلامات اليوم' })).toHaveAttribute(
      'href',
      '/receipts/board',
    );
    expect(card.getByText('اليوم: 4')).toBeInTheDocument();
    expect(card.getByText('متأخرة: 2')).toBeInTheDocument();
    expect(card.queryByText(/غير موزعة/)).not.toBeInTheDocument();
    expect(card.getByText('بانتظار الاعتماد النهائي: 3')).toBeInTheDocument();
  });

  it('links the executive to the final queue', async () => {
    receiptsApi(api, EXECUTIVE);
    api.on('GET /api/v1/lab/today/', () =>
      json(200, {
        alerts: [],
        my_tasks: [],
        team_tasks: null,
        cards: [{ kind: 'receipts.morning', data: { today: 'x' } }],
      }),
    );
    goto('/');
    renderApp(<App />);
    const link = await screen.findByRole('link', { name: 'استلامات اليوم' });
    expect(link).toHaveAttribute('href', '/receipts/final');
    expect(screen.getByText('اليوم: 0')).toBeInTheDocument();
  });
});

describe('soil project card', () => {
  it('offers the three requests and lists the project’s receipts', async () => {
    receiptsApi(api, [...REGISTRAR, 'lab.receipts.view']);
    api.on('GET /api/v1/soil/projects/5/', () =>
      json(200, soilProject({ stage: 6, has_log: true, recommendations: recommendations() })),
    );
    api.on('GET /api/v1/receipts/', () =>
      json(
        200,
        page([
          receipt({ mg: 'TEST-001', state: 'approved' }),
          receipt({ id: 22, letter_number: 'TEST-502', mg: 'TEST-0011' }),
        ]),
      ),
    );
    api.on('GET /api/v1/settlement/sets/', () => json(200, page([])));
    goto('/soil/projects/5');
    renderApp(<App />);
    const card = within(await screen.findByRole('region', { name: 'طلب استلام لهذا المشروع' }));
    expect(card.getByRole('link', { name: 'قاع حفر' })).toHaveAttribute(
      'href',
      '/receipts/new?mg=TEST-001&kind=pit',
    );
    expect(await card.findByRole('link', { name: 'TEST-501' })).toHaveAttribute(
      'href',
      '/receipts/21',
    );
    expect(card.getByText('معتمد')).toBeInTheDocument();
    expect(card.queryByRole('link', { name: 'TEST-502' })).not.toBeInTheDocument();
    expect(api.called('GET /api/v1/receipts/')[0]?.query.get('q')).toBe('TEST-001');
  });
});
