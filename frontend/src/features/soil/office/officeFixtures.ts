// Fake soil office data for the Phase 7 screen tests. Demo values only («تجريبي»).
export const DESCRIBER = ['lab.access', 'lab.soil.view', 'lab.soil.describe'];
export const REVIEWER = [
  'lab.access',
  'lab.soil.view',
  'lab.soil.describe',
  'lab.soil.review',
  'lab.soil.calculate',
  'lab.money.view',
];
export const WRITER = ['lab.access', 'lab.soil.view', 'lab.soil.write'];
export const FINAL = [
  'lab.access',
  'lab.soil.view',
  'lab.final_approve',
  'lab.money.view',
  'lab.alerts.view_all',
];

const TERMS = {
  density: ['Very loose', 'Loose', 'Loose to medium dense', 'Medium dense', 'Dense', 'Very dense'],
  consistency: ['Very soft', 'Soft', 'Medium stiff', 'Very stiff', 'Hard'],
  weathering: ['Fresh', 'Slightly weathered', 'Moderately weathered', 'Highly weathered'],
  fracturing: ['Very highly fractured', 'Highly fractured', 'Moderately fractured', 'Massive'],
};

export const LOG_CHECKS = [
  'راجعت تصنيف كل الطبقات',
  'منسوب المياه مطابق لقراءة الحفار',
  'حد التأسيس والتحمل مدخلين',
  'سمك الردم الهندسي والبحص مدخلين',
  'عمق الحفر لا يقف داخل طبقة ردم',
  'تأكدت من مناسيب الشوارع ومنسوب الأرض الطبيعية',
];

export const WRITER_CHECKS = [
  'الشوارع',
  'رقم القطعة والمخطط وبيانات القطعة',
  'الاسم حسب الصك',
  'منسوب التأسيس',
  'التحمل',
  'صلاحية التربة للدفان',
  'اللوج والطبقات',
  'إضافة أي ملاحظات يكتبها المهندس',
  'التحقق من الصور',
];

export function layer(overrides: Record<string, unknown> = {}) {
  return {
    position: 0,
    depth_from: '0.00',
    depth_to: '1.50',
    soil_type: 'رمل — Sand',
    driller_type: '',
    kind: 'soil',
    cohesive: false,
    colour: '',
    moisture: '',
    density: '',
    weathering: '',
    fracturing: '',
    boulders: '',
    boulders_percent: null,
    note: '',
    rqd: '',
    core_recovery: '',
    english: 'Sand',
    n_values: [12, 18],
    suggested_density: 'Medium dense',
    suggested_fracturing: null,
    ...overrides,
  };
}

export function borehole(name: string, layers: unknown[]) {
  return {
    name,
    lat: '24.4672000',
    lng: '39.6111000',
    easting: 561930.12,
    northing: 2706090.45,
    water_depth: '3.20',
    water_reference: '',
    ground_level: '',
    layers,
    spt: [
      {
        depth_from: '1.50',
        depth_to: '1.95',
        n1: 5,
        n2: 6,
        n3: 6,
        n: 12,
        skip: '',
        skip_blows: null,
        skip_cm: null,
        skip_text: '',
      },
    ],
  };
}

export function description(overrides: Record<string, unknown> = {}) {
  return {
    id: 31,
    soil_project: 5,
    mg: 'TEST-001',
    status: 'review',
    ground_level: 'أعلى من الشارع 20 سم',
    street_levels: {},
    notes: '',
    samples_request: '',
    samples_due: null,
    submitted_at: '2026-12-29T12:00:00+03:00',
    boreholes: [
      borehole('B1', [
        layer({ driller_type: 'رمل طيني — Clayey Sand' }),
        layer({
          position: 1,
          depth_from: '1.50',
          depth_to: null,
          soil_type: 'صخر بازلت — Basalt Rock',
          kind: 'rock',
          n_values: [],
          suggested_density: null,
          rqd: '40 60',
          english: 'Basalt Rock (RQD=40–60%)',
          suggested_fracturing: {
            value: 'Highly to moderately fractured',
            low: 'Highly fractured',
            high: 'Moderately fractured',
          },
        }),
      ]),
      borehole('B2', [layer({ colour: 'بني', moisture: 'جاف', density: 'Dense' })]),
    ],
    missing: [],
    water: { measured_in: 'B1', depth: '3.20' },
    terms: TERMS,
    log_checks: LOG_CHECKS,
    ...overrides,
  };
}

export function recommendations(overrides: Record<string, unknown> = {}) {
  return {
    depth: '1.50',
    bearing: '2.00',
    fill_cm: '50.0',
    gravel_cm: '10.0',
    excavation: '2.10',
    water_depth: '3.20',
    water_below: '1.70',
    water_source: 'B1',
    base: 'soil',
    note: '',
    checks: LOG_CHECKS,
    engineer_message: 'التأسيس 1.5 م والتحمل 2 كجم',
    parsed: { depth: 1.5, bearing: 2 },
    approved_at: '2026-12-29T13:00:00+03:00',
    approved_by_name: 'مهندس تجريبي',
    edited: false,
    frozen_at: null,
    summary: 'التأسيس 1.5 م — التحمل 2 كجم/سم² — على تربة — المياه 3.2 م',
    edits: [],
    ...overrides,
  };
}

export function report(overrides: Record<string, unknown> = {}) {
  return {
    writer: 4,
    writer_name: 'كاتب تجريبي',
    due: '2026-12-31',
    note: '',
    assigned_at: '2026-12-29T14:00:00+03:00',
    returns: 0,
    return_note: '',
    current_number: null,
    served_number: null,
    reviewed_at: null,
    working_since: null,
    working_done_at: null,
    working_needed: false,
    working_red: false,
    final_rejected_at: null,
    final_reject_reason: '',
    issued_at: null,
    unpaid_reason: '',
    verify_url: '',
    versions: [],
    working_files: [],
    writer_checks: WRITER_CHECKS,
    review_checks: [...WRITER_CHECKS, 'الحسابات'],
    ...overrides,
  };
}

export function version(number: number, overrides: Record<string, unknown> = {}) {
  return {
    number,
    original_name: `TEST-001-v${String(number)}.pdf`,
    uploaded_by_name: 'كاتب تجريبي',
    uploaded_at: '2026-12-30T09:00:00+03:00',
    is_correction: false,
    correction_reason: '',
    has_stamped: false,
    stamp: {},
    approved_at: null,
    approved_by_name: '',
    ...overrides,
  };
}

export function footing(overrides: Record<string, unknown> = {}) {
  return {
    id: 61,
    width: 2,
    length: 2,
    settlement: 18.4037,
    error_code: '',
    result: {
      width: 2,
      length: 2,
      settlement: 18.4037,
      error: '',
      template: 'spread',
      case: 'Spread',
      q0: 200,
      thickness: 5,
    },
    file_name: 'TEST-001-2x2.xlsx',
    ...overrides,
  };
}

export function calcSet(overrides: Record<string, unknown> = {}) {
  return {
    id: 51,
    reference: 'TEST-001',
    tag: '',
    kind: 'spread',
    mode: 'auto',
    header_project: 'Soil investigation TEST-001',
    header_district: 'العزيزية',
    header_client: 'Test client',
    header_date: '2026-12-29',
    bearing: 2,
    es: null,
    depth: 1.5,
    thickness: null,
    water_depth: 3.2,
    rock_cd: null,
    rock_q: 1,
    rock_v: 0.25,
    rock_j: 1,
    rock_mr: 300,
    rock_qun: 50,
    template: 'water',
    case: 'Spread + water',
    location: 'العزيزية',
    header_english: false,
    footings: [footing()],
    files: [],
    created_by: 1,
    created_at: '2026-12-29T13:00:00+03:00',
    updated_at: '2026-12-29T13:00:00+03:00',
    ...overrides,
  };
}

export function finalCard(overrides: Record<string, unknown> = {}) {
  return {
    id: 5,
    mg: 'TEST-001',
    stage: 9,
    customer_name: 'سالم التجريبي',
    district: 'العزيزية',
    plot_number: '56',
    building_type: 'سكني',
    boreholes: 2,
    party_name: '',
    office_name: 'مكتب تجريبي',
    is_trial: true,
    pay_status: 'unpaid',
    pay_exception: '',
    price: '3000.00',
    paid: false,
    writer_name: 'كاتب تجريبي',
    due: '2026-12-31',
    writing_seconds: 7200,
    late: false,
    returns: 1,
    opened_on: '2026-12-28',
    site_date: '2026-12-29',
    days_to_site: 1,
    state: 'wait',
    final_reject_reason: '',
    unpaid_reason: '',
    issued_at: null,
    served_number: null,
    ...overrides,
  };
}
