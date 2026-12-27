// P1-T10: roles and permissions (D-046..D-051). Written first, by Opus.
// /admin/roles lists roles (name in the UI language, user count, «أساسي» badge for
// seeded roles); each name links to /admin/roles/<id>. «دور جديد» -> /admin/roles/new.
// The editor: «الاسم بالعربية», «الاسم بالإنجليزية», «الوصف», permissions grouped by
// module (one fieldset per module, checkbox per code labelled in the UI language).
// A non-superuser cannot tick codes they do not hold (D-050): those are disabled.
// «حفظ الدور» POSTs or PATCHes {name_ar, name_en, description, permissions}.
// «حذف الدور» exists only for custom roles; with users it is disabled and explains why.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import { adminApi } from './adminFixtures';

const PERMISSIONS = [
  {
    code: 'admin.audit.view',
    module: 'admin',
    label_en: 'View the audit log',
    label_ar: 'عرض سجل التدقيق',
  },
  {
    code: 'admin.users.manage',
    module: 'admin',
    label_en: 'Manage users',
    label_ar: 'إدارة المستخدمين',
  },
  {
    code: 'barcode.access',
    module: 'barcode',
    label_en: 'Use barcode reports',
    label_ar: 'استخدام تقارير الباركود',
  },
  {
    code: 'lab.access',
    module: 'lab',
    label_en: 'Use the internal lab',
    label_ar: 'استخدام المختبر الداخلي',
  },
];

function role(overrides: Record<string, unknown> = {}) {
  return {
    id: 11,
    key: '',
    name_en: 'Front desk',
    name_ar: 'الاستقبال',
    description: '',
    is_seeded: false,
    legacy_key: '',
    permissions: ['barcode.access'],
    user_count: 0,
    ...overrides,
  };
}

const SEEDED = role({
  id: 2,
  key: 'administrator',
  name_en: 'Administrator',
  name_ar: 'مدير النظام',
  is_seeded: true,
  user_count: 3,
  permissions: ['admin.audit.view', 'admin.users.manage'],
});

let api: FakeApi;

beforeEach(() => {
  api = adminApi(new FakeApi());
  api.on('GET /api/v1/access/permissions/', () => json(200, PERMISSIONS));
  api.on('GET /api/v1/access/roles/', () => json(200, [SEEDED, role()]));
  api.on('GET /api/v1/access/roles/11/', () => json(200, role()));
  api.on('GET /api/v1/access/roles/2/', () => json(200, SEEDED));
  api.install();
});

afterEach(async () => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
  await setLanguage('ar');
});

describe('roles list', () => {
  it('lists roles with user counts and marks seeded ones', async () => {
    goto('/admin/roles');
    renderApp(<App />);
    expect(await screen.findByRole('heading', { name: 'الأدوار والصلاحيات' })).toBeInTheDocument();
    expect(await screen.findByRole('link', { name: 'الاستقبال' })).toHaveAttribute(
      'href',
      '/admin/roles/11',
    );
    expect(screen.getByRole('link', { name: 'مدير النظام' })).toBeInTheDocument();
    expect(screen.getByText('أساسي')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'دور جديد' })).toHaveAttribute(
      'href',
      '/admin/roles/new',
    );
  });

  it('uses English names in English', async () => {
    await setLanguage('en');
    goto('/admin/roles');
    renderApp(<App />);
    expect(await screen.findByRole('link', { name: 'Front desk' })).toBeInTheDocument();
  });
});

describe('role editor', () => {
  it('groups permissions by module and disables codes the admin lacks', async () => {
    goto('/admin/roles/11');
    renderApp(<App />);
    const barcode = await screen.findByRole('group', { name: 'الباركود' });
    expect(
      within(barcode).getByRole('checkbox', { name: 'استخدام تقارير الباركود' }),
    ).toBeChecked();
    const lab = screen.getByRole('group', { name: 'المختبر' });
    expect(within(lab).getByRole('checkbox', { name: 'استخدام المختبر الداخلي' })).toBeDisabled();
    expect(screen.getByRole('group', { name: 'الإدارة' })).toBeInTheDocument();
  });

  it('saves changes', async () => {
    api.on('PATCH /api/v1/access/roles/11/', () => json(200, role()));
    goto('/admin/roles/11');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('checkbox', { name: 'عرض سجل التدقيق' }));
    await u.click(screen.getByRole('button', { name: 'حفظ الدور' }));
    await waitFor(() =>
      expect(api.called('PATCH /api/v1/access/roles/11/')[0]?.body).toEqual({
        name_ar: 'الاستقبال',
        name_en: 'Front desk',
        description: '',
        permissions: ['admin.audit.view', 'barcode.access'],
      }),
    );
    expect(await screen.findByRole('status')).toHaveTextContent('تم الحفظ.');
  });

  it('creates a new role and opens it', async () => {
    api.on('POST /api/v1/access/roles/', () =>
      json(201, role({ id: 12, name_en: 'Drivers', name_ar: 'السائقون' })),
    );
    api.on('GET /api/v1/access/roles/12/', () =>
      json(200, role({ id: 12, name_en: 'Drivers', name_ar: 'السائقون' })),
    );
    goto('/admin/roles/new');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.type(await screen.findByLabelText('الاسم بالعربية'), 'السائقون');
    await u.type(screen.getByLabelText('الاسم بالإنجليزية'), 'Drivers');
    await u.click(screen.getByRole('button', { name: 'حفظ الدور' }));
    await waitFor(() => expect(window.location.pathname).toBe('/admin/roles/12'));
    expect(api.called('POST /api/v1/access/roles/')[0]?.body).toMatchObject({
      name_ar: 'السائقون',
      name_en: 'Drivers',
      permissions: [],
    });
  });

  it('shows the server refusal for a code the admin does not hold', async () => {
    api.on('PATCH /api/v1/access/roles/11/', () =>
      json(400, {
        code: 'invalid',
        detail: 'x',
        fields: { permissions: [{ code: 'permission_not_held', message: 'x' }] },
      }),
    );
    goto('/admin/roles/11');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'حفظ الدور' }));
    expect(await screen.findByRole('alert')).toBeInTheDocument();
  });

  it('deletes an unused custom role after confirmation', async () => {
    api.on('DELETE /api/v1/access/roles/11/', () => json(204));
    goto('/admin/roles/11');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'حذف الدور' }));
    await u.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'تأكيد' }));
    await waitFor(() => expect(window.location.pathname).toBe('/admin/roles'));
    expect(api.called('DELETE /api/v1/access/roles/11/')).toHaveLength(1);
  });

  it('never offers to delete a seeded role', async () => {
    goto('/admin/roles/2');
    renderApp(<App />);
    await screen.findByRole('button', { name: 'حفظ الدور' });
    expect(screen.queryByRole('button', { name: 'حذف الدور' })).not.toBeInTheDocument();
  });

  it('explains why a role in use cannot be deleted', async () => {
    api.on('GET /api/v1/access/roles/11/', () => json(200, role({ user_count: 2 })));
    goto('/admin/roles/11');
    renderApp(<App />);
    expect(await screen.findByRole('button', { name: 'حذف الدور' })).toBeDisabled();
    expect(screen.getByText('لا يمكن حذفه: يحمله 2 من المستخدمين.')).toBeInTheDocument();
  });
});
