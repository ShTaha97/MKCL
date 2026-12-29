// P10: the compaction screens: the list, the new request, the detail actions, the technician's
// entry with live PASS/FAIL and the send gate, the final queue, contracts and the F08 report.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json, user } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import { livePoint } from './shared';

vi.setConfig({ testTimeout: 30_000 });

const MANAGER = ['lab.access', 'lab.compaction.manage', 'lab.money.view'];
const EXECUTIVE = ['lab.access', 'lab.final_approve'];

let api: FakeApi;

function signIn(permissions: string[], id = 1) {
  sessionStorage.setItem('mkcl.section', 'lab');
  api.signedIn(user({ id, username: 'dmk', display_name: 'موظف تجريبي', permissions }));
  api.on('GET /api/v1/lab/today/', () =>
    json(200, { alerts: [], my_tasks: [], team_tasks: null, cards: [] }),
  );
  api.on('GET /api/v1/compaction/technicians/', () => json(200, [{ id: 1, name: 'فني تجريبي' }]));
}

function row(overrides: Record<string, unknown> = {}) {
  return {
    id: 5,
    number: 'TEST-010',
    template: 'general',
    template_label: 'الأساسي (منسوب تأسيس)',
    source: 'ext',
    customer: 3,
    customer_name: 'عميل تجريبي',
    customer_code: 'C-0001',
    project: null,
    project_text: 'فيلا تجريبية',
    address: 'قباء',
    plot_number: '12',
    required: 95,
    urgent: false,
    state: 'new',
    state_label: 'طلب جديد',
    pay_status: 'unpaid',
    technician: null,
    technician_name: '',
    contract: null,
    contract_number: '',
    result: '',
    return_reason: '',
    is_trial: true,
    created_at: '2026-12-29T08:00:00+03:00',
    ...overrides,
  };
}

function point(overrides: Record<string, unknown> = {}) {
  return {
    id: 11,
    order: 1,
    label: '1',
    wc: null,
    wet: null,
    note: '',
    dry: null,
    pct: null,
    passed: null,
    photos: [],
    ...overrides,
  };
}

function detail(overrides: Record<string, unknown> = {}) {
  return {
    ...row(),
    permit: false,
    permit_no: '',
    road_no: '',
    road_len: '',
    station: '',
    road_width: '',
    mdd: null,
    omc: null,
    layer_thk: 30,
    material: 'Subgrade',
    surface: 'Leveled',
    test_location: '',
    test_date: '2026-12-29',
    note: '',
    checked_by_name: '',
    approved_by_name: '',
    points: [] as unknown[],
    events: [{ id: 1, text: 'سُجّل الطلب', actor_name: 'موظف تجريبي', at: '2026-12-29T08:00:00' }],
    missing: ['mdd', 'points'],
    result_label: '',
    ...overrides,
  };
}

beforeEach(() => {
  api = new FakeApi();
  api.install();
});

afterEach(async () => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  sessionStorage.clear();
  await setLanguage('ar');
});

describe('rules', () => {
  it('computes dry density, the percentage and PASS on the printed value', () => {
    const fail = livePoint('2.200', '8.0', '2.150', 95);
    expect(fail.dry?.toFixed(3)).toBe('2.037');
    expect(fail.pct?.toFixed(1)).toBe('94.7');
    expect(fail.passed).toBe(false);
    expect(livePoint('2.300', '٦', '2.150', 95).passed).toBe(true);
    expect(livePoint('', '6', '2.150', 95)).toEqual({ dry: null, pct: null, passed: null });
    expect(livePoint('2.3', '6', '', 95).passed).toBeNull();
  });
});

describe('requests', () => {
  it('lists requests by tab and opens a new request', async () => {
    signIn(MANAGER);
    api.on('GET /api/v1/compaction/', () =>
      json(200, { count: 1, next: null, previous: null, results: [row({ urgent: true })] }),
    );
    goto('/compaction');
    renderApp(<App />);
    const link = await screen.findByRole('link', { name: 'TEST-010' });
    const tr = within(link.closest('tr') as HTMLElement);
    expect(tr.getByText('طلب جديد')).toBeInTheDocument();
    expect(tr.getByText('مستعجل')).toBeInTheDocument();
    await userEvent.setup().click(screen.getByText('الصادرة'));
    await waitFor(() =>
      expect(api.called('GET /api/v1/compaction/').at(-1)?.query.get('tab')).toBe('issued'),
    );
    expect(screen.getByRole('link', { name: 'طلب دمك جديد' })).toBeInTheDocument();
    expect(screen.getByRole('group', { name: 'الدمك' })).toBeInTheDocument();
  });

  it('registers a road request with its own fields', async () => {
    signIn(MANAGER);
    api.on('GET /api/v1/compaction/contracts/', () =>
      json(200, { count: 0, next: null, previous: null, results: [] }),
    );
    api.on('GET /api/v1/master/customers/', () =>
      json(200, {
        count: 1,
        next: null,
        previous: null,
        results: [{ id: 3, name: 'عميل تجريبي', code: 'C-0001' }],
      }),
    );
    api.on('POST /api/v1/compaction/', () => json(201, detail()));
    api.on('GET /api/v1/compaction/5/', () => json(200, detail()));
    goto('/compaction/new');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByText('المخططات/الطرق (+ المحطة)'));
    await u.type(screen.getByLabelText('المحطة'), '0+500');
    await u.click(screen.getByRole('combobox', { name: 'العميل' }));
    await u.click(await screen.findByRole('option', { name: 'عميل تجريبي (C-0001)' }));
    await u.click(screen.getByRole('button', { name: 'تسجيل الطلب' }));
    await waitFor(() => expect(api.called('POST /api/v1/compaction/')).toHaveLength(1));
    const body = api.called('POST /api/v1/compaction/')[0]?.body as Record<string, unknown>;
    expect(body).toMatchObject({ template: 'plan', station: '0+500', customer: 3, required: 95 });
    expect(await screen.findByText('سُجّل الطلب', { exact: false })).toBeInTheDocument();
  });

  it('marks paid, then assigns, and checks a sent request', async () => {
    signIn(MANAGER);
    let current = detail();
    api.on('GET /api/v1/compaction/5/', () => json(200, current));
    api.on('POST /api/v1/compaction/5/payment/', () => {
      current = detail({ state: 'paid', pay_status: 'paid' });
      return json(200, current);
    });
    api.on('POST /api/v1/compaction/5/assign/', () => {
      current = detail({ state: 'assigned', technician: 1, technician_name: 'فني تجريبي' });
      return json(200, current);
    });
    goto('/compaction/5');
    renderApp(<App />);
    const u = userEvent.setup();
    expect(await screen.findByText('يُوزّع الطلب بعد السداد.')).toBeInTheDocument();
    await u.click(screen.getByText('مسدد'));
    await waitFor(() =>
      expect(api.called('POST /api/v1/compaction/5/payment/')[0]?.body).toEqual({
        pay_status: 'paid',
      }),
    );
    await u.click(await screen.findByRole('combobox', { name: 'الفني' }));
    await u.click(await screen.findByRole('option', { name: 'فني تجريبي' }));
    await u.click(screen.getByRole('button', { name: 'توزيع' }));
    await waitFor(() =>
      expect(api.called('POST /api/v1/compaction/5/assign/')[0]?.body).toEqual({
        technician: 1,
        urgent: false,
      }),
    );
    // The assigned technician (here the same person) gets the entry button.
    expect(await screen.findByRole('link', { name: 'إدخال النتائج' })).toBeInTheDocument();
  });

  it('shows the points with their results and returns with a reason', async () => {
    signIn(MANAGER);
    api.on('GET /api/v1/compaction/5/', () =>
      json(
        200,
        detail({
          state: 'review',
          result: 'fail',
          result_label: 'غير مطابق',
          missing: [],
          points: [
            point({ wc: '8.0', wet: '2.200', dry: '2.037', pct: '94.7', passed: false }),
            point({
              id: 12,
              label: '2',
              wc: '6.0',
              wet: '2.300',
              dry: '2.170',
              pct: '100.9',
              passed: true,
            }),
          ],
        }),
      ),
    );
    api.on('POST /api/v1/compaction/5/return/', () => json(200, detail({ state: 'assigned' })));
    goto('/compaction/5');
    renderApp(<App />);
    const u = userEvent.setup();
    expect(await screen.findByText('FAIL')).toBeInTheDocument();
    expect(screen.getByText('PASS')).toBeInTheDocument();
    expect(screen.getAllByText('غير مطابق').length).toBeGreaterThan(0);
    expect(screen.getByRole('button', { name: 'تشييك واعتماد' })).toBeInTheDocument();
    await u.click(screen.getByRole('button', { name: 'إعادة' }));
    const dialog = await screen.findByRole('dialog');
    await u.type(within(dialog).getByRole('textbox'), 'أعد النقطة');
    await u.click(within(dialog).getByRole('button', { name: 'إعادة' }));
    await waitFor(() =>
      expect(api.called('POST /api/v1/compaction/5/return/')[0]?.body).toEqual({
        reason: 'أعد النقطة',
      }),
    );
  });
});

describe('technician entry', () => {
  it('shows live PASS/FAIL and keeps sending off until saved and complete', async () => {
    signIn(MANAGER);
    let current = detail({
      state: 'assigned',
      technician: 1,
      mdd: '2.150',
      points: [point()],
      missing: ['point_values', 'point_photos'],
    });
    api.on('GET /api/v1/compaction/5/', () => json(200, current));
    api.on('PUT /api/v1/compaction/5/entry/', () => {
      current = {
        ...current,
        points: [point({ wc: '8.0', wet: '2.200', photos: [{ id: 3 }] })],
        missing: [],
      };
      return json(200, current);
    });
    api.on('POST /api/v1/compaction/5/send/', () => {
      current = { ...current, state: 'review' };
      return json(200, current);
    });
    goto('/compaction/5/entry');
    renderApp(<App />);
    const u = userEvent.setup();
    const group = await screen.findByRole('group', { name: 'النقطة 1' });
    const send = screen.getByRole('button', { name: 'إرسال للتشييك' });
    expect(send).toBeDisabled();
    expect(screen.getByText('صورة لكل نقطة')).toBeInTheDocument();
    await u.type(within(group).getByLabelText('الرطوبة %'), '8.0');
    await u.type(within(group).getByLabelText('الكثافة الرطبة (g/cm³)'), '2.200');
    expect(within(group).getByText('94.7%')).toBeInTheDocument();
    expect(within(group).getByText('FAIL')).toBeInTheDocument();
    expect(send).toBeDisabled();
    await u.click(screen.getByRole('button', { name: 'حفظ' }));
    await waitFor(() => expect(api.called('PUT /api/v1/compaction/5/entry/')).toHaveLength(1));
    const body = api.called('PUT /api/v1/compaction/5/entry/')[0]?.body as {
      points: unknown[];
    };
    expect(body.points).toEqual([{ id: 11, label: '1', wc: '8.0', wet: '2.200' }]);
    const ready = await screen.findByRole('button', { name: 'إرسال للتشييك' });
    await waitFor(() => expect(ready).toBeEnabled());
    await u.click(ready);
    await waitFor(() => expect(api.called('POST /api/v1/compaction/5/send/')).toHaveLength(1));
    expect(
      api.called('POST /api/v1/compaction/5/send/')[0]?.headers.get('Idempotency-Key'),
    ).toBeTruthy();
  });
});

describe('final approval, contracts and the report', () => {
  it('approves from the final queue', async () => {
    signIn(EXECUTIVE);
    api.on('GET /api/v1/compaction/final/', () =>
      json(200, [row({ state: 'decided', result: 'pass', technician_name: 'فني تجريبي' })]),
    );
    api.on('POST /api/v1/compaction/5/approve/', () => json(200, detail({ state: 'approved' })));
    goto('/compaction/final');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'اعتماد نهائي: TEST-010' }));
    expect(await screen.findByText('اعتُمد TEST-010.')).toBeInTheDocument();
  });

  it('shows a trip contract with its linked sample', async () => {
    signIn(MANAGER);
    api.on('GET /api/v1/compaction/contracts/7/', () =>
      json(200, {
        id: 7,
        number: 'TEST-011',
        customer: 3,
        customer_name: 'عميل تجريبي',
        project: null,
        project_text: '',
        plot_number: '',
        ctype: 'trip',
        ctype_label: 'بالطلعة',
        point_price: null,
        points: 0,
        value: '5000.00',
        trips: 3,
        paid_amount: '0.00',
        total: '5000.00',
        pay_label: 'غير مسدد',
        includes_sample: true,
        sample_type: 'abc',
        sample_id: 4,
        sample_code: 'AG-TEST-1',
        includes_level: false,
        receipt: null,
        receipt_number: '',
        requests: 0,
        note: '',
        is_trial: true,
        created_at: '2026-12-29T08:00:00+03:00',
      }),
    );
    api.on('GET /api/v1/compaction/', () =>
      json(200, { count: 0, next: null, previous: null, results: [] }),
    );
    goto('/compaction/contracts/7');
    renderApp(<App />);
    expect(await screen.findByText('AG-TEST-1')).toBeInTheDocument();
    expect(screen.getByText('ضمن العقد')).toBeInTheDocument();
    expect(screen.getByText('بالطلعة (عقد يشمل خدمات)')).toBeInTheDocument();
  });

  it('prints the F08 report with the draft watermark', async () => {
    signIn(MANAGER);
    const blank = {
      label: '',
      wc: '',
      wet: '',
      dry: '',
      mdd: '',
      pct: '',
      required: '',
      result: '',
    };
    api.on('GET /api/v1/compaction/5/report/', () =>
      json(200, {
        number: 'TEST-010',
        template: 'plan',
        customer_code: 'C-0001',
        client_name: 'عميل تجريبي',
        project: 'طريق',
        address: '',
        plot_number: '',
        permit_no: '',
        road_no: 'R1',
        station: '0+500',
        road_width: '12',
        test_date: '2026-12-29',
        test_location: '',
        layer_thk: 20,
        material: 'Subbase',
        surface: 'Leveled',
        mdd: '2.150',
        omc: '',
        required: 95,
        points: [
          {
            label: '1',
            wc: '8.0',
            wet: '2.200',
            dry: '2.037',
            mdd: '2.150',
            pct: '94.7',
            required: '95',
            result: 'FAIL',
          },
          blank,
          blank,
          blank,
          blank,
        ],
        result: 'fail',
        result_label: 'غير مطابق',
        tested_by: 'فني تجريبي',
        checked_by: '',
        approved_by: '',
        approved: false,
        is_trial: false,
        watermark: 'مسودة',
      }),
    );
    goto('/compaction/5/report');
    renderApp(<App />);
    expect(
      await screen.findByText('FIELD DENSITY BY NUCLEAR GAUGE METHODS REPORT'),
    ).toBeInTheDocument();
    expect(screen.getByText('مسودة')).toBeInTheDocument();
    expect(screen.getByText('FAIL')).toBeInTheDocument();
    expect(screen.getByText('0+500')).toBeInTheDocument();
    expect(screen.getByText('مسودة — بانتظار الاعتماد')).toBeInTheDocument();
  });
});

function contract(overrides: Record<string, unknown> = {}) {
  return {
    id: 7,
    number: 'TEST-011',
    customer: 3,
    customer_name: 'عميل تجريبي',
    project: null,
    project_text: '',
    plot_number: '',
    ctype: 'trip',
    ctype_label: 'بالطلعة',
    point_price: null,
    points: 0,
    value: '5000.00',
    trips: 3,
    paid_amount: '0.00',
    total: '5000.00',
    pay_label: 'غير مسدد',
    includes_sample: false,
    sample_type: null,
    sample_id: null,
    sample_code: '',
    includes_level: false,
    receipt: null as number | null,
    receipt_number: '',
    requests: 0,
    note: '',
    is_trial: true,
    created_at: '2026-12-29T08:00:00+03:00',
    ...overrides,
  };
}

describe('contracts and my tests', () => {
  it('lists contracts with their linked sample', async () => {
    signIn(MANAGER);
    api.on('GET /api/v1/compaction/contracts/', () =>
      json(200, {
        count: 2,
        next: null,
        previous: null,
        results: [
          contract({ sample_code: 'AG-TEST-1' }),
          contract({ id: 8, number: 'TEST-012', ctype: 'point', pay_label: null }),
        ],
      }),
    );
    goto('/compaction/contracts');
    renderApp(<App />);
    const link = await screen.findByRole('link', { name: 'TEST-011' });
    const tr = within(link.closest('tr') as HTMLElement);
    expect(tr.getByText('AG-TEST-1')).toBeInTheDocument();
    expect(tr.getByText('بالطلعة (عقد يشمل خدمات)')).toBeInTheDocument();
    const other = within(
      screen.getByRole('link', { name: 'TEST-012' }).closest('tr') as HTMLElement,
    );
    expect(other.getByText('بالنقطة (فواتير شهرية)')).toBeInTheDocument();
    expect(other.getAllByText('—')).toHaveLength(2);
    expect(screen.getByRole('link', { name: 'عقد جديد' })).toBeInTheDocument();
  });

  it('says so when there are no contracts', async () => {
    signIn(MANAGER);
    api.on('GET /api/v1/compaction/contracts/', () =>
      json(200, { count: 0, next: null, previous: null, results: [] }),
    );
    goto('/compaction/contracts');
    renderApp(<App />);
    expect(await screen.findByText('لا توجد عقود بعد.')).toBeInTheDocument();
  });

  it('creates a trip contract with a sample test and a level receipt', async () => {
    signIn(MANAGER);
    api.on('GET /api/v1/master/customers/', () =>
      json(200, {
        count: 1,
        next: null,
        previous: null,
        results: [{ id: 3, name: 'عميل تجريبي', code: 'C-0001' }],
      }),
    );
    api.on('POST /api/v1/compaction/contracts/', () => json(201, contract()));
    api.on('GET /api/v1/compaction/contracts/7/', () => json(200, contract()));
    api.on('GET /api/v1/compaction/', () =>
      json(200, { count: 0, next: null, previous: null, results: [] }),
    );
    goto('/compaction/contracts/new');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('combobox', { name: 'العميل' }));
    await u.click(await screen.findByRole('option', { name: 'عميل تجريبي (C-0001)' }));
    await u.type(screen.getByLabelText('سعر النقطة'), '25');
    await u.click(screen.getByText('بالطلعة (عقد يشمل خدمات)'));
    expect(screen.queryByLabelText('سعر النقطة')).not.toBeInTheDocument();
    await u.type(screen.getByLabelText('المشروع'), 'مخطط تجريبي');
    await u.type(screen.getByLabelText('القطعة'), '12');
    await u.type(screen.getByLabelText('قيمة العقد'), '5000');
    await u.type(screen.getByLabelText('عدد الطلعات'), '3');
    await u.type(screen.getByLabelText('المدفوع'), '1000');
    await u.click(screen.getByLabelText('اختبار عينة'));
    await u.click(screen.getByRole('combobox', { name: 'نوع العينة' }));
    await u.click(await screen.findByRole('option', { name: 'ABC' }));
    await u.click(screen.getByLabelText('استلام منسوب'));
    await u.click(screen.getByLabelText('سجل تجريبي'));
    await u.click(screen.getByRole('button', { name: 'حفظ العقد' }));
    await waitFor(() => expect(api.called('POST /api/v1/compaction/contracts/')).toHaveLength(1));
    const body = api.called('POST /api/v1/compaction/contracts/')[0]?.body;
    expect(body).toMatchObject({
      customer: 3,
      ctype: 'trip',
      project_text: 'مخطط تجريبي',
      plot_number: '12',
      value: '5000',
      paid_amount: '1000',
      trips: 3,
      includes_sample: true,
      sample_type: 'abc',
      includes_level: true,
      is_trial: true,
    });
    expect(body).not.toHaveProperty('point_price');
    expect(await screen.findByText('لا توجد طلبات لهذا العقد.')).toBeInTheDocument();
  });

  it('shows the server error when a contract cannot be saved', async () => {
    signIn(MANAGER);
    api.on('GET /api/v1/master/customers/', () =>
      json(200, {
        count: 1,
        next: null,
        previous: null,
        results: [{ id: 3, name: 'عميل تجريبي', code: 'C-0001' }],
      }),
    );
    api.on('POST /api/v1/compaction/contracts/', () =>
      json(403, { code: 'permission_denied', detail: 'x' }),
    );
    goto('/compaction/contracts/new');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('combobox', { name: 'العميل' }));
    await u.click(await screen.findByRole('option', { name: 'عميل تجريبي (C-0001)' }));
    await u.click(screen.getByRole('button', { name: 'حفظ العقد' }));
    expect(await screen.findByRole('alert')).toBeInTheDocument();
    expect(api.called('POST /api/v1/compaction/contracts/')[0]?.body).toMatchObject({
      ctype: 'point',
      point_price: null,
    });
  });

  it('links a level receipt to a contract and lists its requests', async () => {
    signIn(MANAGER);
    let current = contract({
      ctype: 'point',
      point_price: '25.00',
      points: 4,
      includes_level: true,
    });
    api.on('GET /api/v1/compaction/contracts/7/', () => json(200, current));
    api.on('GET /api/v1/compaction/', () =>
      json(200, { count: 1, next: null, previous: null, results: [row({ contract: 7 })] }),
    );
    api.on('GET /api/v1/receipts/', () =>
      json(200, {
        count: 1,
        next: null,
        previous: null,
        results: [{ id: 9, letter_number: 'LV-0009', client_name: 'عميل تجريبي' }],
      }),
    );
    api.on('POST /api/v1/compaction/contracts/7/link-receipt/', () => {
      current = { ...current, receipt: 9, receipt_number: 'LV-0009' };
      return json(200, current);
    });
    goto('/compaction/contracts/7');
    renderApp(<App />);
    expect(await screen.findByRole('link', { name: 'TEST-010' })).toBeInTheDocument();
    expect(screen.getByText('25.00')).toBeInTheDocument();
    const u = userEvent.setup();
    await u.type(screen.getByRole('combobox', { name: 'اختر طلب الاستلام' }), 'LV');
    await u.click(await screen.findByRole('option', { name: 'LV-0009 — عميل تجريبي' }));
    await u.click(screen.getByRole('button', { name: 'ربط الاستلام' }));
    await waitFor(() =>
      expect(api.called('POST /api/v1/compaction/contracts/7/link-receipt/')).toHaveLength(1),
    );
    expect(api.called('POST /api/v1/compaction/contracts/7/link-receipt/')[0]?.body).toEqual({
      receipt: 9,
    });
    expect(await screen.findByText('رُبط الاستلام وأصبح سداده ضمن العقد.')).toBeInTheDocument();
  });

  it('shows why a receipt could not be linked', async () => {
    signIn(MANAGER);
    api.on('GET /api/v1/compaction/contracts/7/', () =>
      json(200, contract({ includes_level: true })),
    );
    api.on('GET /api/v1/compaction/', () =>
      json(200, { count: 0, next: null, previous: null, results: [] }),
    );
    api.on('GET /api/v1/receipts/', () =>
      json(200, {
        count: 1,
        next: null,
        previous: null,
        results: [{ id: 9, letter_number: 'LV-0009', client_name: 'عميل تجريبي' }],
      }),
    );
    api.on('POST /api/v1/compaction/contracts/7/link-receipt/', () =>
      json(400, {
        code: 'invalid',
        detail: 'x',
        fields: { receipt: [{ code: 'receipt_approved', message: 'x' }] },
      }),
    );
    goto('/compaction/contracts/7');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('combobox', { name: 'اختر طلب الاستلام' }));
    await u.click(await screen.findByRole('option', { name: 'LV-0009 — عميل تجريبي' }));
    await u.click(screen.getByRole('button', { name: 'ربط الاستلام' }));
    expect(await screen.findByRole('alert')).toBeInTheDocument();
  });

  it('lists my assigned tests with the return reason', async () => {
    signIn(MANAGER);
    api.on('GET /api/v1/compaction/mine/', () =>
      json(200, [
        row({ urgent: true, state: 'assigned', return_reason: 'أعد النقطة الثانية' }),
        row({ id: 6, number: 'TEST-013', project_text: '', address: '', is_trial: false }),
      ]),
    );
    goto('/compaction/mine');
    renderApp(<App />);
    expect(await screen.findByText('أعد النقطة الثانية', { exact: false })).toBeInTheDocument();
    expect(screen.getByText('مستعجل')).toBeInTheDocument();
    expect(screen.getAllByRole('link', { name: 'إدخال النتائج' })).toHaveLength(2);
  });

  it('says so when nothing is assigned to me', async () => {
    signIn(MANAGER);
    api.on('GET /api/v1/compaction/mine/', () => json(200, []));
    goto('/compaction/mine');
    renderApp(<App />);
    expect(await screen.findByText('لا توجد اختبارات موزّعة عليك.')).toBeInTheDocument();
  });
});
