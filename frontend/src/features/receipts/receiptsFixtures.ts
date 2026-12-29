// Fake level-receipt data for the Phase 8 screen tests. Demo values only («تجريبي»).
import { json, user, type FakeApi } from '@/test/fakeApi';

export const REGISTRAR = ['lab.access', 'lab.receipts.register', 'lab.money.view', 'lab.soil.view'];
export const DISTRIBUTOR = [
  'lab.access',
  'lab.receipts.view',
  'lab.receipts.register',
  'lab.receipts.manage',
  'lab.money.view',
];
export const TECHNICIAN = ['lab.access', 'lab.receipts.perform'];
export const EXECUTIVE = ['lab.access', 'lab.receipts.view', 'lab.final_approve', 'lab.money.view'];

export function receiptsApi(api: FakeApi, permissions: string[] = DISTRIBUTOR): FakeApi {
  sessionStorage.setItem('mkcl.section', 'lab');
  api.signedIn(user({ id: 1, username: 'rcv', display_name: 'موظف تجريبي', permissions }));
  api.on('GET /api/v1/lab/today/', () =>
    json(200, { alerts: [], my_tasks: [], team_tasks: null, cards: [] }),
  );
  api.on('GET /api/v1/receipts/technicians/', () =>
    json(200, [
      { id: 7, name: 'فني تجريبي 1' },
      { id: 8, name: 'فني تجريبي 2' },
    ]),
  );
  return api;
}

export function receipt(overrides: Record<string, unknown> = {}) {
  return {
    id: 21,
    number: 'RC-9001',
    letter_number: 'TEST-501',
    kind: 'soil',
    kind_label: 'منسوب تأسيس — على تربة',
    state: 'new',
    state_label: 'بانتظار التوزيع',
    source: 'project',
    mg: 'TEST-001',
    title: 1,
    client_name: 'سالم التجريبي',
    plot_number: '56',
    plan: '1234',
    district: 'العزيزية',
    depth: '1.50',
    bearing: '2.00',
    base: 'soil',
    summary_confirmed: true,
    visit_date: '2026-12-29',
    urgent: false,
    exception_reason: '',
    technician: null,
    technician_name: '',
    comparison: '',
    difference: null,
    danger: false,
    wide: false,
    mismatch: '',
    decision: '',
    decision_auto: false,
    return_reason: '',
    pay_status: 'unpaid',
    is_paid: false,
    is_trial: true,
    parent: null,
    has_child: false,
    created_at: '2026-12-29T08:00:00+03:00',
    ...overrides,
  };
}

export function visit(overrides: Record<string, unknown> = {}) {
  return {
    reading_n: '1.50',
    reading_s: '1.52',
    reading_e: '1.48',
    reading_w: '1.50',
    pit_level: null,
    level: '1.50',
    after: null,
    spread: '0.04',
    street: 'N',
    street_label: 'الشارع الشمالي',
    bottom: 'natural',
    bottom_label: 'تربة طبيعية مطابقة للوج',
    note: '',
    by_name: 'فني تجريبي 1',
    at: '2026-12-29T10:00:00+03:00',
    ...overrides,
  };
}

export function detail(overrides: Record<string, unknown> = {}) {
  return {
    ...receipt(),
    phone: '0550000000',
    report_ref: 'TEST-001',
    office_name: '',
    note: '',
    soil_project: 5,
    past_summary: null,
    customer: 9,
    external_file: null,
    exception_from: null,
    decision_reason: '',
    decided_by_name: '',
    decided_at: null,
    approved_by_name: '',
    approved_at: null,
    child: null,
    visit: null,
    photos: [],
    notes: [],
    events: [],
    letter_text: 'نص مطابق.\nيلزم الدمك.',
    generated_text: 'نص مطابق.\nيلزم الدمك.',
    may_recheck: false,
    ...overrides,
  };
}

export function page<T>(results: T[]) {
  return { count: results.length, next: null, previous: null, results };
}

export function board(receipts: Record<string, unknown>[] = [receipt()]) {
  return {
    today: '2026-12-29',
    technicians: [
      { id: 7, name: 'فني تجريبي 1' },
      { id: 8, name: 'فني تجريبي 2' },
    ],
    days: [
      {
        day: '2026-12-29',
        receipts: receipts.map((row) => ({ suggested: null, suggested_name: '', ...row })),
      },
      { day: '2026-12-30', receipts: [] },
    ],
  };
}

export function letter(overrides: Record<string, unknown> = {}) {
  return {
    number: 'RC-9001',
    letter_number: 'TEST-501',
    date: '2026-12-29',
    title: 'محضر استلام منسوب التأسيس',
    addressee_prefix: 'السيد',
    addressee_suffix: 'المحترم',
    client_name: 'سالم التجريبي',
    greeting: 'السلام عليكم ورحمة الله وبركاته:',
    paragraphs: ['بناءً على طلبكم لنا لاستلام منسوب التأسيس.', 'نفيدكم بأن المنسوب مطابق.'],
    closing: '" هذا ولكم منا خالص الشكر والتقدير "',
    company_name: 'شركة مجاز الخليج المحدودة',
    company_short: '( MKCL)',
    signatory_name: 'مدير تجريبي',
    signatory_title: 'مدير المختبر',
    phones: '0500000000',
    watermark: 'draft',
    status: 'unpaid',
    is_trial: false,
    qr_url: null,
    assets: {
      letterhead: '/api/v1/receipts/assets/letterhead/',
      signature: '/api/v1/receipts/assets/signature/',
      stamp: '/api/v1/receipts/assets/stamp/',
    },
    ...overrides,
  };
}

export function past(overrides: Record<string, unknown> = {}) {
  return {
    id: 3,
    mg: 'MG-1200',
    client_name: 'عميل سابق تجريبي',
    plot_number: '12',
    plan: '99',
    district: 'قباء',
    depth: '2.00',
    bearing: '1.50',
    street: '',
    base: 'soil',
    note: '',
    updated_at: '2026-12-29T08:00:00+03:00',
    ...overrides,
  };
}
