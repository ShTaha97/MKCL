// Fake soil data for the Phase 6 screen tests. Demo values only («تجريبي»).
import { json, user, type FakeApi } from '@/test/fakeApi';

export const REGISTRAR = [
  'lab.access',
  'lab.soil.view',
  'lab.soil.register',
  'lab.inbox.manage',
  'lab.money.view',
  'master.customer.create',
  'master.plot.edit',
];
export const DISPATCHER = [
  'lab.access',
  'lab.soil.view',
  'lab.soil.dispatch',
  'master.plot.approve',
];
export const DRILLER = ['lab.access', 'lab.soil.drill'];

export function soilApi(api: FakeApi, permissions: string[] = REGISTRAR): FakeApi {
  sessionStorage.setItem('mkcl.section', 'lab');
  api.signedIn(user({ id: 1, username: 'soil', display_name: 'موظف تجريبي', permissions }));
  api.on('GET /api/v1/lab/today/', () =>
    json(200, { alerts: [], my_tasks: [], team_tasks: null, cards: [] }),
  );
  api.on('GET /api/v1/ai/status/', () => json(200, { configured: true }));
  // The route screen reads the rigs for its rig picker.
  api.on('GET /api/v1/soil/rigs/', () => json(200, []));
  return api;
}

export function soilProject(overrides: Record<string, unknown> = {}) {
  return {
    id: 5,
    mg: 'TEST-001',
    stage: 2,
    stage_label: 'التسجيل وفتح الملف',
    delivered_at: null,
    opened_on: '2026-12-28',
    customer: 7,
    customer_name: 'سالم التجريبي',
    customer_mobile: '0550000000',
    project: 9,
    plot: null,
    plot_info: null,
    office: null,
    inbox_item: null,
    party_type: 'client',
    party_name: '',
    agreed_by: '',
    building_type: 'سكني',
    floors: '2',
    city: 'المدينة المنورة',
    district: 'العزيزية',
    plan: '1234',
    plot_number: '56',
    boreholes: 2,
    borehole_plan: '',
    priority: 'normal',
    is_big: false,
    price: '3000.00',
    pay_status: 'paid',
    pay_exception: '',
    client_attends: false,
    consultant_attends: false,
    consultant_number: '',
    bentonite: false,
    engineer_attends: false,
    notes: '',
    lat: null,
    lng: null,
    location_approximate: false,
    utm: null,
    is_trial: true,
    created_at: '2026-12-28T08:00:00+03:00',
    deed_file: null,
    deed_reading: {},
    deed_confirmed: {},
    deed_confirmed_at: null,
    events: [
      {
        from_stage: null,
        to_stage: 1,
        action: 'agreed',
        note: '',
        actor_name: 'موظف تجريبي',
        at: '2026-12-28T08:00:00+03:00',
      },
      {
        from_stage: 1,
        to_stage: 2,
        action: 'registered',
        note: '',
        actor_name: 'موظف تجريبي',
        at: '2026-12-28T08:00:01+03:00',
      },
    ],
    log_lines: [{ level: 'ok', text: 'سُجّل الطلب التجريبي', at: '2026-12-28T08:00:00+03:00' }],
    moves: [{ to: 3, action: 'file_opened', needs_note: false }],
    stamps: [],
    has_log: false,
    log_id: null,
    log_status: null,
    recommendations: null,
    report: null,
    calculation_ready: false,
    ...overrides,
  };
}

export function page<T>(results: T[]) {
  return { count: results.length, next: null, previous: null, results };
}

export const RIG = {
  id: 1,
  name: 'حفارة تجريبية 1',
  order: 1,
  is_active: true,
  driller: 3,
  driller_name: 'حفار تجريبي',
};
export const RIG2 = {
  id: 2,
  name: 'حفارة تجريبية 2',
  order: 2,
  is_active: true,
  driller: null,
  driller_name: '',
};

export function stop(overrides: Record<string, unknown> = {}) {
  return {
    id: 11,
    lane: 21,
    position: 0,
    soil_project: 5,
    mg: 'TEST-001',
    code: 'TEST-001',
    client: 'سالم التجريبي',
    district: 'العزيزية',
    priority: 'normal',
    note: '',
    time: '7:00',
    tag: '',
    engineer: null,
    engineer_name: '',
    engineer_check: '',
    merged_with_previous: false,
    total_boreholes: null,
    total_cores: null,
    wait_reason: '',
    state: 'planned',
    problem: '',
    plot_approved: false,
    ...overrides,
  };
}

export function board(overrides: Record<string, unknown> = {}) {
  return {
    id: 1,
    day: '2026-12-29',
    approved_at: null,
    approved_by_name: '',
    lanes: [
      {
        id: 21,
        rig: RIG,
        is_off: false,
        stops: [
          stop(),
          stop({
            id: 12,
            code: 'TEST-002',
            soil_project: 6,
            client: 'عميل تجريبي 2',
            position: 1,
            priority: 'urgent',
            plot_approved: true,
          }),
        ],
      },
      { id: 22, rig: RIG2, is_off: false, stops: [] },
    ],
    waiting: [
      stop({
        id: 13,
        lane: null,
        code: 'TEST-003',
        soil_project: 7,
        client: 'عميل تجريبي 3',
        wait_reason: 'طلب العميل التأجيل',
      }),
    ],
    waiting_payment: [{ id: 8, mg: 'TEST-004', customer_name: 'عميل تجريبي 4' }],
    unapproved_plots: ['TEST-001'],
    changes: [
      { text: 'أضيف موعد TEST-001', actor_name: 'موظف تجريبي', at: '2026-12-28T09:00:00+03:00' },
    ],
    ...overrides,
  };
}

export function routeStop(overrides: Record<string, unknown> = {}) {
  return {
    ...stop(),
    mobile: '0550000000',
    lat: '24.4672000',
    lng: '39.6111000',
    navigation_url:
      'https://www.google.com/maps/dir/?api=1&destination=24.4672,39.6111&travelmode=driving',
    log_id: null,
    ...overrides,
  };
}

export function soilLog(overrides: Record<string, unknown> = {}) {
  return {
    id: 31,
    soil_project: 5,
    mg: 'TEST-001',
    customer_name: 'سالم التجريبي',
    status: 'work',
    ground_level: '',
    street_levels: {},
    notes: '',
    hold_reason: '',
    hold_since: null,
    arrived_at: '2026-12-29T07:00:00+03:00',
    submitted_at: null,
    boreholes: [
      {
        name: 'B1',
        lat: null,
        lng: null,
        easting: null,
        northing: null,
        gps_accuracy: null,
        gps_source: '',
        outside_reason: '',
        water_depth: '',
        water_reference: '',
        water_remeasure: false,
        ground_level: '',
        layers: [],
        spt: [],
      },
    ],
    photos: [],
    missing: [
      { code: 'site_photos', text: 'صور القطعة من الأربع جهات', borehole: '' },
      { code: 'borehole_undescribed', text: 'توصيف B1', borehole: 'B1' },
    ],
    ...overrides,
  };
}
