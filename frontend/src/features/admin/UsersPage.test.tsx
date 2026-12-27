// P1-T10: the users screens (D-071..D-074). Written first, by Opus.
// /admin/users lists accounts (search «بحث» -> ?q=, status filter «الكل» «النشطون»
// «الموقوفون» -> ?active=); each person's name links to /admin/users/<id>.
// «إضافة مستخدم» opens a dialog; after «إنشاء الحساب» the dialog shows the
// temporary password once («كلمة المرور المؤقتة», copy button «نسخ», «تم» closes).
// /admin/users/<id>: details form («حفظ التغييرات», username shown but not editable),
// roles («حفظ الأدوار», PUT /access/users/<id>/roles/; roles the admin may not give
// are disabled), and actions behind a confirmation dialog («تأكيد»):
// «إيقاف الحساب», «إعادة تفعيل الحساب», «كلمة مرور مؤقتة جديدة».
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import { account, adminApi, ME, page } from './adminFixtures';

let api: FakeApi;

beforeEach(() => {
  api = adminApi(new FakeApi());
  api.on('GET /api/v1/users/', () => json(200, page([account()])));
  api.on('GET /api/v1/users/7/', () => json(200, account()));
  api.install();
});

afterEach(async () => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
  await setLanguage('ar');
});

describe('users list', () => {
  it('lists people with their roles and status', async () => {
    goto('/admin/users');
    renderApp(<App />);
    expect(await screen.findByRole('heading', { name: 'المستخدمون' })).toBeInTheDocument();
    expect(await screen.findByRole('link', { name: 'نورة السالم' })).toHaveAttribute(
      'href',
      '/admin/users/7',
    );
    expect(screen.getByText('nora')).toBeInTheDocument();
    expect(screen.getByText('مدير الباركود')).toBeInTheDocument();
    expect(screen.getByText('نشط')).toBeInTheDocument();
  });

  it('searches and filters on the server', async () => {
    goto('/admin/users');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.type(await screen.findByLabelText('بحث'), 'نورة');
    await waitFor(() =>
      expect(api.called('GET /api/v1/users/').some((c) => c.query.get('q') === 'نورة')).toBe(true),
    );
    await u.click(screen.getByRole('radio', { name: 'الموقوفون' }));
    await waitFor(() =>
      expect(api.called('GET /api/v1/users/').some((c) => c.query.get('active') === 'false')).toBe(
        true,
      ),
    );
  });

  it('shows a clear empty state', async () => {
    api.on('GET /api/v1/users/', () => json(200, page([])));
    goto('/admin/users');
    renderApp(<App />);
    expect(await screen.findByText('لا يوجد مستخدمون مطابقون.')).toBeInTheDocument();
  });

  it('is refused without the permission', async () => {
    api.signedIn({ ...ME, permissions: ['barcode.access'] });
    goto('/admin/users');
    renderApp(<App />);
    expect(await screen.findByText('ليست لديك صلاحية لفتح هذه الشاشة.')).toBeInTheDocument();
    expect(api.called('GET /api/v1/users/')).toHaveLength(0);
  });
});

describe('adding a user', () => {
  it('creates the account and shows the temporary password once', async () => {
    api.on('POST /api/v1/users/', () =>
      json(201, {
        user: account({ id: 8, username: 'salem', display_name: 'سالم', roles: [] }),
        temporary_password: 'Kq7m-Tx4p-Rw9z',
      }),
    );
    goto('/admin/users');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'إضافة مستخدم' }));
    const dialog = await screen.findByRole('dialog');
    await u.type(within(dialog).getByLabelText('اسم المستخدم'), 'salem');
    await u.type(within(dialog).getByLabelText('الاسم الظاهر'), 'سالم');
    await u.click(within(dialog).getByRole('checkbox', { name: 'مدير الباركود' }));
    expect(within(dialog).getByRole('checkbox', { name: 'مدير المختبر' })).toBeDisabled();
    await u.click(within(dialog).getByRole('button', { name: 'إنشاء الحساب' }));

    expect(await within(dialog).findByText('Kq7m-Tx4p-Rw9z')).toBeInTheDocument();
    expect(within(dialog).getByText('كلمة المرور المؤقتة')).toBeInTheDocument();
    const [call] = api.called('POST /api/v1/users/');
    expect(call?.body).toEqual({
      username: 'salem',
      display_name: 'سالم',
      email: '',
      mobile: '',
      barcode_display_name: '',
      roles: [3],
    });

    await u.click(within(dialog).getByRole('button', { name: 'نسخ' }));
    expect(await navigator.clipboard.readText()).toBe('Kq7m-Tx4p-Rw9z');

    await u.click(within(dialog).getByRole('button', { name: 'تم' }));
    await waitFor(() => expect(screen.queryByText('Kq7m-Tx4p-Rw9z')).not.toBeInTheDocument());
  });

  it('shows field errors from the server', async () => {
    api.on('POST /api/v1/users/', () =>
      json(400, {
        code: 'invalid',
        detail: 'x',
        fields: { username: [{ code: 'unique', message: 'x' }] },
      }),
    );
    goto('/admin/users');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'إضافة مستخدم' }));
    const dialog = await screen.findByRole('dialog');
    await u.type(within(dialog).getByLabelText('اسم المستخدم'), 'nora');
    await u.type(within(dialog).getByLabelText('الاسم الظاهر'), 'x');
    await u.click(within(dialog).getByRole('button', { name: 'إنشاء الحساب' }));
    expect(await within(dialog).findByText('هذه القيمة مستخدمة من قبل.')).toBeInTheDocument();
  });
});

describe('one user', () => {
  it('edits details but never the username', async () => {
    api.on('PATCH /api/v1/users/7/', () => json(200, account({ display_name: 'نورة' })));
    goto('/admin/users/7');
    renderApp(<App />);
    const u = userEvent.setup();
    const name = await screen.findByLabelText('الاسم الظاهر');
    expect(screen.queryByRole('textbox', { name: 'اسم المستخدم' })).not.toBeInTheDocument();
    expect(screen.getByText('nora')).toBeInTheDocument();
    await u.clear(name);
    await u.type(name, 'نورة');
    await u.click(screen.getByRole('button', { name: 'حفظ التغييرات' }));
    await waitFor(() => expect(api.called('PATCH /api/v1/users/7/')).toHaveLength(1));
    expect(api.called('PATCH /api/v1/users/7/')[0]?.body).not.toHaveProperty('username');
    expect(await screen.findByRole('status')).toHaveTextContent('تم الحفظ.');
  });

  it('saves roles', async () => {
    api.on('PUT /api/v1/access/users/7/roles/', () => json(200, { roles: [2, 3] }));
    goto('/admin/users/7');
    renderApp(<App />);
    const u = userEvent.setup();
    const roles = await screen.findByRole('group', { name: 'الأدوار' });
    expect(within(roles).getByRole('checkbox', { name: 'مدير الباركود' })).toBeChecked();
    await u.click(within(roles).getByRole('checkbox', { name: 'مدير النظام' }));
    await u.click(screen.getByRole('button', { name: 'حفظ الأدوار' }));
    await waitFor(() =>
      expect(api.called('PUT /api/v1/access/users/7/roles/')[0]?.body).toEqual({ roles: [2, 3] }),
    );
  });

  it('suspends only after confirmation', async () => {
    api.on('POST /api/v1/users/7/suspend/', () => json(200, account({ is_active: false })));
    goto('/admin/users/7');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'إيقاف الحساب' }));
    expect(api.called('POST /api/v1/users/7/suspend/')).toHaveLength(0);
    const dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('button', { name: 'تأكيد' }));
    await waitFor(() => expect(api.called('POST /api/v1/users/7/suspend/')).toHaveLength(1));
    expect(await screen.findByRole('button', { name: 'إعادة تفعيل الحساب' })).toBeInTheDocument();
    expect(screen.getByText('موقوف')).toBeInTheDocument();
  });

  it('issues a new temporary password after confirmation and shows it once', async () => {
    api.on('POST /api/v1/users/7/temporary-password/', () =>
      json(200, { temporary_password: 'Zx8c-Vb2n-Mm4k' }),
    );
    goto('/admin/users/7');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'كلمة مرور مؤقتة جديدة' }));
    await u.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'تأكيد' }));
    expect(await screen.findByText('Zx8c-Vb2n-Mm4k')).toBeInTheDocument();
  });

  it('offers no suspend or temporary password on your own account', async () => {
    api.on('GET /api/v1/users/1/', () =>
      json(200, account({ id: 1, username: 'admin1', display_name: 'مدير' })),
    );
    goto('/admin/users/1');
    renderApp(<App />);
    await screen.findByLabelText('الاسم الظاهر');
    expect(screen.queryByRole('button', { name: 'إيقاف الحساب' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'كلمة مرور مؤقتة جديدة' })).not.toBeInTheDocument();
  });

  it('protects a superuser from an admin who is not one', async () => {
    api.on('GET /api/v1/users/7/', () =>
      json(200, account({ is_superuser: true, manageable: false })),
    );
    goto('/admin/users/7');
    renderApp(<App />);
    expect(
      await screen.findByText('هذا حساب مدير أعلى، لا يعدّله إلا مدير أعلى.'),
    ).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'حفظ التغييرات' })).toBeDisabled();
    expect(screen.queryByRole('button', { name: 'إيقاف الحساب' })).not.toBeInTheDocument();
  });

  it('protects someone with permissions the admin lacks (D-075)', async () => {
    api.on('GET /api/v1/users/7/', () => json(200, account({ manageable: false })));
    goto('/admin/users/7');
    renderApp(<App />);
    expect(
      await screen.findByText('لديه صلاحيات ليست لديك، فلا يعدّله إلا من يحمل كل صلاحياته.'),
    ).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'حفظ التغييرات' })).toBeDisabled();
    expect(await screen.findByRole('button', { name: 'حفظ الأدوار' })).toBeDisabled();
    expect(screen.queryByRole('button', { name: 'إيقاف الحساب' })).not.toBeInTheDocument();
  });
});
