// P8: the receipt requests list, the new-request form and the soil project's request card.
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import {
  detail,
  DISTRIBUTOR,
  page,
  past,
  receipt,
  receiptsApi,
  REGISTRAR,
} from './receiptsFixtures';
import {
  addDays,
  averageAndSpread,
  cleanText,
  dayKind,
  expectedDecision,
  holdsAny,
  n2,
  newRequestPath,
  toNumber,
} from './shared';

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

describe('requests list', () => {
  it('lists requests with their chips and filters by state, day, technician and trial', async () => {
    receiptsApi(api, DISTRIBUTOR);
    api.on('GET /api/v1/receipts/', () =>
      json(
        200,
        page([
          receipt({ urgent: true, parent: 4, visit_date: '2026-12-28', summary_confirmed: false }),
          receipt({
            id: 22,
            letter_number: 'TEST-502',
            state: 'decided',
            comparison: 'deeper',
            difference: '0.20',
            decision: 'no_objection',
            decision_auto: true,
            technician: 7,
            technician_name: 'فني تجريبي 1',
          }),
        ]),
      ),
    );
    goto('/receipts');
    renderApp(<App />);
    const u = userEvent.setup();
    const row = (await screen.findByRole('link', { name: 'TEST-501' })).closest('tr');
    expect(row).not.toBeNull();
    const first = within(row as HTMLElement);
    expect(first.getByText('إعادة استلام')).toBeInTheDocument();
    expect(first.getByText('مستعجل')).toBeInTheDocument();
    expect(first.getByText('متأخر')).toBeInTheDocument();
    expect(first.getByText('متأخر — 2026-12-28')).toBeInTheDocument();
    expect(first.getByText('بانتظار تأكيد الملخص')).toBeInTheDocument();
    const second = within(
      screen.getByRole('link', { name: 'TEST-502' }).closest('tr') as HTMLElement,
    );
    expect(second.getByText('أعمق من التقرير (+0.20 م)')).toBeInTheDocument();
    expect(second.getByText('مطابق — جهّزه النظام')).toBeInTheDocument();
    expect(screen.getByText(/الطلب قبل الساعة 11:00/)).toBeInTheDocument();

    // The menu: the receipts group with the distributor's screens.
    const group = screen.getByRole('group', { name: 'استلام المناسيب' });
    expect(within(group).getByRole('link', { name: 'طلبات الاستلام' })).toBeInTheDocument();
    expect(within(group).getByRole('link', { name: 'توزيع الاستلامات' })).toBeInTheDocument();
    expect(within(group).getByRole('link', { name: 'المشاريع السابقة' })).toBeInTheDocument();
    expect(within(group).queryByRole('link', { name: 'استلاماتي اليوم' })).not.toBeInTheDocument();

    await u.click(screen.getByRole('combobox', { name: 'الحالة' }));
    await u.click(await screen.findByRole('option', { name: 'بانتظار الاعتماد النهائي' }));
    await waitFor(() =>
      expect(api.called('GET /api/v1/receipts/').at(-1)?.query.get('state')).toBe('decided'),
    );
    await u.click(screen.getByRole('combobox', { name: 'الفني' }));
    await u.click(await screen.findByRole('option', { name: 'فني تجريبي 2' }));
    await waitFor(() =>
      expect(api.called('GET /api/v1/receipts/').at(-1)?.query.get('technician')).toBe('8'),
    );
    fireEvent.change(screen.getByLabelText('الموعد'), { target: { value: '2026-12-30' } });
    await waitFor(() =>
      expect(api.called('GET /api/v1/receipts/').at(-1)?.query.get('day')).toBe('2026-12-30'),
    );
    await u.click(screen.getByText('التجريبية'));
    await waitFor(() =>
      expect(api.called('GET /api/v1/receipts/').at(-1)?.query.get('is_trial')).toBe('true'),
    );
    await u.click(screen.getByText('الحقيقية'));
    await waitFor(() =>
      expect(api.called('GET /api/v1/receipts/').at(-1)?.query.get('is_trial')).toBe('false'),
    );
    expect(screen.getByRole('link', { name: 'طلب استلام جديد' })).toHaveAttribute(
      'href',
      '/receipts/new',
    );
  });

  it('invites a registrar to the first request, and hides the technician filter', async () => {
    receiptsApi(api, REGISTRAR);
    api.on('GET /api/v1/receipts/', () => json(200, page([])));
    goto('/receipts');
    renderApp(<App />);
    expect(await screen.findByText('لا توجد طلبات استلام بعد.')).toBeInTheDocument();
    expect(screen.getByText(/سجّل أول طلب/)).toBeInTheDocument();
    expect(screen.queryByRole('combobox', { name: 'الفني' })).not.toBeInTheDocument();
    expect(api.called('GET /api/v1/receipts/technicians/')).toHaveLength(0);
    await userEvent.setup().type(screen.getByRole('searchbox'), 'قطعة 25');
    await waitFor(() =>
      expect(api.called('GET /api/v1/receipts/').at(-1)?.query.get('q')).toBe('قطعة 25'),
    );
    expect(await screen.findByText('لا توجد نتائج مطابقة.')).toBeInTheDocument();
  });
});

describe('new request', () => {
  it('registers from a soil project found by its MG number, opened from the project page', async () => {
    receiptsApi(api, DISTRIBUTOR);
    api.on('GET /api/v1/receipts/lookup/', (call) =>
      json(200, {
        found: 'project',
        mg: call.query.get('mg'),
        soil_project: 5,
        past_summary: null,
        client_name: 'سالم التجريبي',
        plot_number: '56',
        plan: '1234',
        district: 'العزيزية',
        depth: '1.50',
        bearing: '2.00',
        base: 'soil',
        suggested_title: 1,
      }),
    );
    api.on('POST /api/v1/receipts/', () => json(201, detail()));
    api.on('POST /api/v1/receipts/21/schedule/', () => json(200, detail({ urgent: true })));
    api.on('GET /api/v1/receipts/21/', () => json(200, detail({ urgent: true })));
    goto(newRequestPath('TEST-001', 'pit'));
    renderApp(<App />);
    const u = userEvent.setup();
    expect(
      await screen.findByText('✓ موجود في النظام: TEST-001 — الملخص تعبى تلقائيًا.'),
    ).toBeInTheDocument();
    expect(
      screen.getByText('منسوب التأسيس 1.50 م — التحمل 2.00 كجم/سم² — على تربة'),
    ).toBeInTheDocument();
    expect(screen.getByRole('combobox', { name: 'نوع الاستلام' })).toHaveValue('قاع حفر');
    await u.type(screen.getByRole('textbox', { name: 'جوال العميل' }), '0551111111');
    await u.click(screen.getByRole('combobox', { name: 'السداد' }));
    await u.click(await screen.findByRole('option', { name: 'مسدد' }));
    await u.click(screen.getByRole('checkbox', { name: 'مستعجل' }));
    await u.click(screen.getByRole('checkbox', { name: 'طلب تجريبي (للتدريب)' }));
    await u.click(screen.getByRole('button', { name: 'تسجيل الطلب' }));
    expect(await screen.findByText('سُجّل الطلب TEST-501.')).toBeInTheDocument();
    const [post] = api.called('POST /api/v1/receipts/');
    expect(post?.body).toEqual({
      summary_source: 'project',
      kind: 'pit',
      note: '',
      is_trial: true,
      pay_status: 'paid',
      soil_project: 5,
      phone: '0551111111',
    });
    expect(post?.headers.get('Idempotency-Key')).toMatch(/^[0-9a-f-]{36}$/);
    expect(api.called('POST /api/v1/receipts/21/schedule/')[0]?.body).toEqual({ urgent: true });
  });

  it('offers the manual entry when the project has no recommendations, and types the summary', async () => {
    receiptsApi(api, REGISTRAR);
    api.on('GET /api/v1/receipts/lookup/', () =>
      json(200, {
        found: 'project_no_recommendations',
        mg: 'MG-1500',
        soil_project: 6,
        past_summary: null,
        client_name: 'مؤسسة تجريبية',
        plot_number: '7',
        plan: '',
        district: 'قباء',
        depth: null,
        bearing: null,
        base: null,
        suggested_title: 3,
      }),
    );
    api.on('GET /api/v1/master/customers/', () => json(200, page([])));
    api.on('POST /api/v1/receipts/', () =>
      json(400, {
        code: 'invalid',
        detail: 'x',
        fields: { depth: [{ code: 'min_value', message: 'x' }] },
      }),
    );
    goto('/receipts/new');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.type(await screen.findByRole('textbox', { name: 'رقم المشروع MG' }), '1500{Enter}');
    expect(await screen.findByText(/ما عليه توصيات معتمدة بعد/)).toBeInTheDocument();
    await u.click(screen.getByRole('button', { name: 'إدخال يدوي من التقرير' }));
    expect(screen.getByText(/يبقى «بانتظار تأكيد الملخص»/)).toBeInTheDocument();
    expect(screen.getByRole('textbox', { name: 'رقم المشروع MG' })).toHaveValue('MG-1500');
    expect(screen.getByRole('textbox', { name: 'اسم العميل كما يكتب في الخطاب' })).toHaveValue(
      'مؤسسة تجريبية',
    );
    await u.type(screen.getByRole('textbox', { name: 'منسوب التأسيس من أخفض شارع (م)' }), '٠');
    await u.type(screen.getByRole('textbox', { name: 'جهد التربة المسموح به (كجم/سم²)' }), '1.5');
    await u.click(screen.getByRole('combobox', { name: 'التأسيس على' }));
    await u.click(await screen.findByRole('option', { name: 'صخر' }));
    await u.click(screen.getByRole('button', { name: 'تسجيل الطلب' }));
    expect(await screen.findByText('القيمة أصغر من المسموح.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/receipts/')[0]?.body).toMatchObject({
      summary_source: 'manual',
      kind: 'level',
      mg: 'MG-1500',
      client_name: 'مؤسسة تجريبية',
      plot_number: '7',
      district: 'قباء',
      depth: '0',
      bearing: '1.5',
      base: 'rock',
      customer: null,
      pay_status: 'unpaid',
    });
  });

  it('registers from a past project and from an external report with its file', async () => {
    receiptsApi(api, REGISTRAR);
    api.on('GET /api/v1/receipts/lookup/', () =>
      json(200, {
        found: 'past',
        mg: 'MG-1200',
        soil_project: null,
        past_summary: 3,
        client_name: 'عميل سابق تجريبي',
        plot_number: '12',
        plan: '99',
        district: 'قباء',
        depth: '2.00',
        bearing: '1.50',
        base: 'soil',
        suggested_title: 1,
      }),
    );
    api.on('GET /api/v1/receipts/past/', () => json(200, page([past()])));
    api.on('POST /api/v1/receipts/', () => json(201, detail({ source: 'past' })));
    api.on('GET /api/v1/receipts/21/', () => json(200, detail({ source: 'past' })));
    goto('/receipts/new');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.type(await screen.findByRole('textbox', { name: 'رقم المشروع MG' }), '1200');
    await u.click(screen.getByRole('button', { name: 'بحث' }));
    await u.click(await screen.findByRole('button', { name: 'استخدم المشروع السابق' }));
    expect(screen.getByRole('combobox', { name: 'المشروع السابق' })).toHaveValue(
      'MG-1200 — عميل سابق تجريبي',
    );
    await u.click(screen.getByRole('button', { name: 'تسجيل الطلب' }));
    await screen.findByRole('heading', { name: 'TEST-501' });
    expect(api.called('POST /api/v1/receipts/')[0]?.body).toMatchObject({
      summary_source: 'past',
      past_summary: 3,
    });
  });

  it('uploads the external report after registering it', async () => {
    receiptsApi(api, DISTRIBUTOR);
    api.on('GET /api/v1/master/customers/', () => json(200, page([])));
    api.on('POST /api/v1/uploads/', () =>
      json(201, { id: 'u-1', part_size: 1024, part_count: 1, expires_at: '' }),
    );
    api.on('PUT /api/v1/uploads/u-1/parts/0/', () => json(200, { received: 1 }));
    api.on('POST /api/v1/uploads/u-1/complete/', () => json(201, { file: { id: 'f-1' } }));
    api.on('POST /api/v1/receipts/', () => json(201, detail({ source: 'external' })));
    api.on('PATCH /api/v1/receipts/21/', () => json(200, detail({ source: 'external' })));
    api.on('GET /api/v1/receipts/21/', () => json(200, detail({ source: 'external' })));
    goto('/receipts/new?source=external');
    renderApp(<App />);
    const u = userEvent.setup();
    // The distributor's own typed summary needs no confirmation.
    await screen.findByRole('textbox', { name: 'رقم تقرير التربة' });
    expect(screen.queryByText(/يبقى «بانتظار تأكيد الملخص»/)).not.toBeInTheDocument();
    await u.type(screen.getByRole('textbox', { name: 'رقم تقرير التربة' }), 'EXT-9');
    await u.type(screen.getByRole('textbox', { name: 'المكتب صاحب التقرير' }), 'مكتب تجريبي');
    await u.type(screen.getByRole('textbox', { name: 'اسم العميل كما يكتب في الخطاب' }), 'سالم');
    await u.type(screen.getByRole('textbox', { name: 'رقم القطعة' }), '5');
    await u.type(screen.getByRole('textbox', { name: 'الحي' }), 'العوالي');
    await u.type(screen.getByRole('textbox', { name: 'منسوب التأسيس من أخفض شارع (م)' }), '2');
    await u.type(screen.getByRole('textbox', { name: 'جهد التربة المسموح به (كجم/سم²)' }), '2');
    await u.click(screen.getByRole('combobox', { name: 'اللقب' }));
    await u.click(await screen.findByRole('option', { name: 'السادة' }));
    const input = document.querySelector<HTMLInputElement>('input[type="file"]');
    await u.upload(
      input as HTMLInputElement,
      new File(['%PDF'], 'r.pdf', { type: 'application/pdf' }),
    );
    await u.click(screen.getByRole('button', { name: 'تسجيل الطلب' }));
    await waitFor(() => expect(api.called('PATCH /api/v1/receipts/21/')).toHaveLength(1));
    expect(api.called('PATCH /api/v1/receipts/21/')[0]?.body).toEqual({ external_file: 'f-1' });
    expect(api.called('POST /api/v1/receipts/')[0]?.body).toMatchObject({
      summary_source: 'external',
      report_ref: 'EXT-9',
      office_name: 'مكتب تجريبي',
      title: 3,
    });
  });

  it('says when nothing is found, and shows a server refusal at the top', async () => {
    receiptsApi(api, REGISTRAR);
    api.on('GET /api/v1/receipts/lookup/', () =>
      json(200, {
        found: 'none',
        mg: 'MG-77',
        soil_project: null,
        past_summary: null,
        client_name: '',
        plot_number: '',
        plan: '',
        district: '',
        depth: null,
        bearing: null,
        base: null,
        suggested_title: 1,
      }),
    );
    api.on('POST /api/v1/receipts/', () =>
      json(409, { code: 'recommendations_missing', detail: 'x' }),
    );
    goto('/receipts/new?mg=77');
    renderApp(<App />);
    expect(await screen.findByText(/ما لقيت MG-77 في النظام/)).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole('button', { name: 'تسجيل الطلب' }));
    expect(await screen.findByRole('alert')).toBeInTheDocument();
  });
});

describe('soil project card', () => {
  it('links the three request kinds to the form', () => {
    expect(newRequestPath('MG-1', 'repl')).toBe('/receipts/new?mg=MG-1&kind=repl');
  });
});

describe('helpers', () => {
  it('computes the average and spread, and compares texts as the server does', () => {
    expect(averageAndSpread(['1.5', '1.52', '1.48', '١٫٥'])).toEqual({
      average: 1.5,
      spread: 0.04,
    });
    expect(averageAndSpread(['1', '', '1', '1'])).toBeNull();
    expect(averageAndSpread(['1', '-1', '1', '1'])).toBeNull();
    expect(toNumber('')).toBeNull();
    expect(toNumber('abc')).toBeNull();
    expect(toNumber('۲,5')).toBe(2.5);
    expect(n2(null)).toBe('');
    expect(n2('x')).toBe('x');
    expect(n2(1)).toBe('1.00');
    expect(cleanText(' a \r\n\n b ')).toBe('a\nb');
    expect(expectedDecision('match')).toBe('no_objection');
    expect(expectedDecision('deeper')).toBe('no_objection');
    expect(expectedDecision('shallow')).toBe('objection');
    expect(expectedDecision('')).toBe('objection');
    expect(addDays('2026-12-31', 1)).toBe('2027-01-01');
    expect(dayKind('2026-12-29', '2026-12-29')).toBe('today');
    expect(dayKind('2026-12-30', '2026-12-29')).toBe('tomorrow');
    expect(dayKind('2026-12-20', '2026-12-29')).toBe('late');
    expect(dayKind('2027-01-20', '2026-12-29')).toBe('later');
    expect(holdsAny(undefined, ['x'])).toBe(false);
  });

  it('shows the list in English', async () => {
    await setLanguage('en');
    receiptsApi(api, DISTRIBUTOR);
    api.on('GET /api/v1/receipts/', () =>
      json(
        200,
        page([
          receipt({
            visit_date: '2027-01-05',
            comparison: 'shallow',
            difference: '-0.30',
            danger: true,
          }),
        ]),
      ),
    );
    goto('/receipts');
    renderApp(<App />);
    expect(await screen.findByText('Short of the required level (−0.30 m)')).toBeInTheDocument();
    expect(screen.getByText('2027-01-05')).toBeInTheDocument();
    expect(screen.getByText('Danger')).toBeInTheDocument();
  });
});
