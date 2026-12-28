// Fake master data for the screen tests (P2-T03). Demo values only.
import { json, user, type FakeApi } from '@/test/fakeApi';

export const ALL_MASTER = [
  'barcode.access',
  'master.customer.create',
  'master.customer.edit',
  'master.customer.view_ids',
  'master.office.manage',
  'master.plot.edit',
  'master.plot.approve',
  'master.project.delete',
];

export function masterApi(api: FakeApi, permissions: string[] = ALL_MASTER): FakeApi {
  sessionStorage.setItem('mkcl.section', 'barcode');
  return api.signedIn(user({ id: 1, username: 'clerk', display_name: 'موظف', permissions }));
}

export function page<T>(results: T[], extra: { next?: string; previous?: string } = {}) {
  return { count: results.length, next: null, previous: null, results, ...extra };
}

export const OFFICE = {
  id: 4,
  name: 'مكتب الإتقان الهندسي',
  cr: '4030000001',
  contact: 'م. خالد',
  phone: '0148000000',
  email: 'office@example.com',
  is_archived: false,
};

export function customer(overrides: Record<string, unknown> = {}) {
  return {
    id: 7,
    code: 'ABCDE1234',
    name: 'سالم التجريبي',
    kind: 'individual',
    id_masked: '••••••6789',
    mobile: '0551234567',
    mobile2: '',
    email: '',
    usual_office: { id: OFFICE.id, name: OFFICE.name },
    notes: 'عميل تجريبي',
    is_archived: false,
    created_at: '2026-12-20T08:15:00+03:00',
    updated_at: '2026-12-20T08:15:00+03:00',
    ...overrides,
  };
}

export function plot(overrides: Record<string, unknown> = {}) {
  return {
    id: 3,
    city: 'المدينة المنورة',
    plan: '1234',
    plot_number: '56',
    key: '1234#56',
    district: 'العزيزية',
    id_type: 'deed',
    deed_number: '910000000001',
    deed_date: '2025-03-01',
    area_m2: '625.00',
    lat: '24.468600',
    lng: '39.614200',
    approved_by: null,
    approved_at: null,
    owners: [
      {
        name: 'سالم التجريبي',
        customer: { id: 7, code: 'ABCDE1234', name: 'سالم التجريبي' },
        since: '2025-03-01',
        is_current: true,
      },
      { name: 'مالك سابق', customer: null, since: null, is_current: false },
    ],
    is_archived: false,
    ...overrides,
  };
}

export function project(overrides: Record<string, unknown> = {}) {
  return {
    id: 11,
    name: 'فيلا سكنية تجريبية',
    customer: { id: 7, code: 'ABCDE1234', name: 'سالم التجريبي' },
    office: { id: OFFICE.id, name: OFFICE.name },
    plot: { id: 3, city: 'المدينة المنورة', key: '1234#56' },
    district: 'العزيزية',
    land_number: '',
    is_archived: false,
    created_at: '2026-12-21T09:00:00+03:00',
    ...overrides,
  };
}

/** The lists every master screen may ask for (pickers, linked projects). */
export function withLists(api: FakeApi): FakeApi {
  return api
    .on('GET /api/v1/master/customers/', () => json(200, page([customer()])))
    .on('GET /api/v1/master/offices/', () => json(200, page([OFFICE])))
    .on('GET /api/v1/master/plots/', () => json(200, page([plot()])))
    .on('GET /api/v1/master/projects/', () => json(200, page([project()])));
}

export function fieldError(field: string, code: string) {
  return json(400, { code: 'invalid', detail: 'x', fields: { [field]: [{ code, message: 'x' }] } });
}

export const IN_USE = json(409, { code: 'in_use', detail: 'x' });
