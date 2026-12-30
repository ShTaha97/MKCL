// Fake barcode data for the screen tests (P3-T07). Demo values only.
import { json, user, type FakeApi } from '@/test/fakeApi';

export const FINAL_USER = [
  'barcode.access',
  'barcode.report.create',
  'barcode.report.view_all',
  'barcode.report.final_approve',
  'barcode.report.view_versions',
  'barcode.report.delete',
  'barcode.report.restamp',
  'barcode.type.manage',
  'master.customer.create',
];

export const ENGINEER = ['barcode.access', 'barcode.report.create'];

export const PEOPLE = [
  { id: 1, display_name: 'موظف تجريبي' },
  { id: 2, display_name: 'مشرف تجريبي' },
];

export const TYPE = {
  id: 5,
  name: 'تقرير فحص التربة التجريبي',
  code: 'MGFD',
  responsible_users: [PEOPLE[0]],
  is_archived: false,
};

export const NO_FLAGS = {
  edit: false,
  editppl: false,
  upload: false,
  send: false,
  reject: false,
  final: false,
  reup: false,
  restamp: false,
  delete: false,
  vdel: false,
  versions: false,
  note: true,
};

export function barcodeApi(api: FakeApi, permissions: string[] = FINAL_USER): FakeApi {
  sessionStorage.setItem('mkcl.section', 'barcode');
  api.signedIn(user({ id: 1, username: 'clerk', display_name: 'موظف تجريبي', permissions }));
  api.on('GET /api/v1/barcode/members/', () => json(200, PEOPLE));
  api.on('GET /api/v1/barcode/types/', () => json(200, [TYPE]));
  // BG-1: the reports page looks for this person's recent bulk job.
  api.on('GET /api/v1/barcode/jobs/', () => json(200, page([])));
  return api;
}

export function row(overrides: Record<string, unknown> = {}) {
  return {
    id: 21,
    number: 'MGFD-17956',
    type: { id: TYPE.id, name: TYPE.name, code: TYPE.code },
    status: 7,
    project: {
      id: 11,
      name: 'فيلا سكنية تجريبية',
      district: 'العزيزية',
      customer: { id: 7, code: 'ABCDE1234', name: 'سالم التجريبي', mobile: '0551234567' },
    },
    office: { id: 4, name: 'مكتب الإتقان التجريبي' },
    responsible: PEOPLE[0],
    approver: PEOPLE[1],
    created_at: '2026-12-20T08:15:00+03:00',
    confirmed_at: null,
    has_file: true,
    ...overrides,
  };
}

export function report(overrides: Record<string, unknown> = {}) {
  const { flags, ...rest } = overrides;
  return {
    ...row(),
    created_by: PEOPLE[0],
    confirmed: false,
    confirmed_by: null,
    current_version: {
      number: 2,
      original_name: 'تقرير-تجريبي.pdf',
      uploaded_at: '2026-12-21T09:00:00+03:00',
      has_stamped: false,
    },
    served_version: null,
    stamp_version: 2,
    restamped: false,
    old: false,
    may_open_original: true,
    ...rest,
    flags: { ...NO_FLAGS, ...(flags as Record<string, boolean> | undefined) },
  };
}

export function page<T>(results: T[], extra: { next?: string; previous?: string } = {}) {
  return { count: results.length, next: null, previous: null, results, ...extra };
}
