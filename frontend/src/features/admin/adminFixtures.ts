// Shared data for the admin screen tests (P1-T10, written first by Opus).
import { json, user, type FakeApi } from '@/test/fakeApi';

export const ADMIN_CODES = [
  'admin.users.manage',
  'admin.roles.manage',
  'admin.audit.view',
  'admin.settings.manage',
  'barcode.access',
];

export const ME = user({
  id: 1,
  username: 'admin1',
  display_name: 'مدير',
  permissions: ADMIN_CODES,
});

export function account(overrides: Record<string, unknown> = {}) {
  return {
    id: 7,
    username: 'nora',
    display_name: 'نورة السالم',
    email: 'nora@example.com',
    mobile: '0551234567',
    barcode_display_name: '',
    is_active: true,
    is_superuser: false,
    must_change_password: false,
    last_login: '2026-12-20T08:15:00+03:00',
    date_joined: '2026-01-04T10:00:00+03:00',
    roles: [{ id: 3, name_en: 'Barcode manager', name_ar: 'مدير الباركود' }],
    manageable: true,
    ...overrides,
  };
}

export function page<T>(results: T[]) {
  return { count: results.length, next: null, previous: null, results };
}

export const ROLE_OPTIONS = [
  { id: 2, name_en: 'Administrator', name_ar: 'مدير النظام', assignable: true },
  { id: 3, name_en: 'Barcode manager', name_ar: 'مدير الباركود', assignable: true },
  { id: 9, name_en: 'Lab manager', name_ar: 'مدير المختبر', assignable: false },
];

export function adminApi(api: FakeApi): FakeApi {
  sessionStorage.setItem('mkcl.section', 'barcode');
  return api.signedIn(ME).on('GET /api/v1/users/role-options/', () => json(200, ROLE_OPTIONS));
}
