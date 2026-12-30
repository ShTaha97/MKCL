// Fake concrete data for the Phase 11 screen tests. Demo values only («تجريبي»).
import { json, user, type FakeApi } from '@/test/fakeApi';

export const OFFICER = [
  'lab.access',
  'lab.concrete.manage',
  'lab.concrete.pour',
  'lab.concrete.receive',
  'lab.concrete.code',
  'lab.concrete.store',
  'lab.concrete.crush',
];
export const EXECUTIVE = ['lab.access', 'lab.final_approve'];

export function concreteApi(api: FakeApi, permissions: string[] = OFFICER): FakeApi {
  sessionStorage.setItem('mkcl.section', 'lab');
  api.signedIn(user({ id: 1, username: 'conc', display_name: 'موظف تجريبي', permissions }));
  api.on('GET /api/v1/lab/today/', () =>
    json(200, { alerts: [], my_tasks: [], team_tasks: null, cards: [] }),
  );
  api.on('GET /api/v1/concrete/people/', () => json(200, [{ id: 7, name: 'فني تجريبي' }]));
  return api;
}

export function specimen(overrides: Record<string, unknown> = {}) {
  return {
    id: 1,
    index: 1,
    sid: 'S1',
    code: 'CN26004782-S1',
    age: 7,
    crush_date: '2027-01-05',
    in_tank: false,
    extracted: true,
    crushed: false,
    weight: null,
    diameter: null,
    length: null,
    load: null,
    fracture: null,
    area: null,
    density: null,
    mpa: null,
    kgf: null,
    crushed_at: null,
    crushed_by_name: '',
    ...overrides,
  };
}

export function age(overrides: Record<string, unknown> = {}) {
  return {
    age: 7,
    crush_date: '2027-01-05',
    status: 'draft',
    note: '',
    early_reason: '',
    early_at: null,
    early_by_name: '',
    extracted_at: null,
    number: '',
    due: false,
    overdue: false,
    ...overrides,
  };
}

export function pour(overrides: Record<string, unknown> = {}) {
  return {
    id: 5,
    ref: 'P-2026-0001',
    state: 'new',
    state_label: 'بانتظار التوزيع',
    is_trial: false,
    customer: 3,
    customer_name: 'مقاول تجريبي',
    customer_code: 'C00012',
    project_text: 'عمارة تجريبية',
    pour_location: 'سقف الدور الأول',
    strength: 'C-35',
    appointment: null,
    approved_appointment: null,
    code: '',
    cast_date: null,
    created_at: '2026-12-29T08:00:00Z',
    project: null,
    consultant: '',
    address: '',
    sta: '',
    cement_type: 'OPC',
    cement_content: '',
    batching_plant: '',
    shape: 'cylinder',
    pour_tech: null,
    pour_tech_name: '',
    planned_count: 6,
    executed_at: null,
    receiver: null,
    receiver_name: '',
    received_at: null,
    path: '',
    received_count: null,
    coded_at: null,
    nc_reason: '',
    nc_at: null,
    nc_fix: '',
    nc_fixed_at: null,
    tank_at: null,
    issued_at: null,
    cylinders: 2,
    loads: [],
    photos: [],
    specimens: [],
    reports: [],
    ...overrides,
  };
}

export function page(results: unknown[]) {
  return { count: results.length, next: null, previous: null, results };
}

export function report(overrides: Record<string, unknown> = {}) {
  const crushed = specimen({
    crushed: true,
    weight: '12500.0',
    diameter: '150.0',
    length: '300.0',
    load: '600.0',
    fracture: 3,
    area: '17671.5',
    density: 2360,
    mpa: '34.0',
    kgf: '346.3',
  });
  return {
    pour: pour({ state: 'tank', code: 'CN26004782' }),
    report: age({ extracted_at: '2026-12-29T09:00:00Z' }),
    specimens: [crushed],
    spec_strength: '35.0',
    avg_mpa: '34.0',
    avg_kgf: '346.3',
    slump: '100',
    concrete_temp: '30',
    cast_date: '2026-12-29',
    received_date: '2026-12-29',
    tested_date: '2026-12-29',
    performed_by: 'فني تجريبي',
    checked_by: '',
    approver_name: '',
    approver_title: 'مدير المختبر',
    ...overrides,
  };
}
