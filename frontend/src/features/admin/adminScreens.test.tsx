// P1-T10: cases the spec files do not cover.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { FakeApi, goto, json } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import { account, adminApi, ME, page } from './adminFixtures';

const REFUSED = { code: 'permission_denied', detail: 'x' };

let api: FakeApi;

beforeEach(() => {
  api = adminApi(new FakeApi());
  api.on('GET /api/v1/users/', () => json(200, page([account()])));
  api.on('GET /api/v1/users/7/', () => json(200, account()));
  api.on('GET /api/v1/audit/events/', () => json(200, page([])));
  api.install();
});

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

describe('audit filter', () => {
  it('asks the server for one group, from the first page', async () => {
    goto('/admin/audit');
    renderApp(<App />);
    const u = userEvent.setup();
    expect(await screen.findByText('لا توجد أحداث.')).toBeInTheDocument();
    await u.click(screen.getByRole('combobox', { name: 'النوع' }));
    await u.click(await screen.findByRole('option', { name: 'الحسابات' }));
    await waitFor(() =>
      expect(
        api.called('GET /api/v1/audit/events/').some((c) => c.query.get('action') === 'accounts.'),
      ).toBe(true),
    );
  });
});

describe('users', () => {
  it('pages through a long list', async () => {
    api.on('GET /api/v1/users/', (call) =>
      json(200, {
        count: 51,
        next: call.query.get('page') ? null : '/api/v1/users/?page=2',
        previous: call.query.get('page') ? '/api/v1/users/' : null,
        results: [account({ must_change_password: true })],
      }),
    );
    goto('/admin/users');
    renderApp(<App />);
    const u = userEvent.setup();
    expect(await screen.findByText('بانتظار تغيير كلمة المرور')).toBeInTheDocument();
    await u.click(screen.getByRole('button', { name: 'التالي' }));
    expect(await screen.findByText('صفحة 2 من 2')).toBeInTheDocument();
  });

  it('shows why the list could not be loaded', async () => {
    api.on('GET /api/v1/users/', () => json(403, REFUSED));
    goto('/admin/users');
    renderApp(<App />);
    expect(await screen.findByRole('alert')).toHaveTextContent('ليست لديك صلاحية لهذا الإجراء.');
  });

  it('says when copying is not possible, and discards the password on close', async () => {
    api.on('POST /api/v1/users/7/temporary-password/', () =>
      json(200, { temporary_password: 'Zx8c-Vb2n-Mm4k' }),
    );
    goto('/admin/users/7');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'كلمة مرور مؤقتة جديدة' }));
    const dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('button', { name: 'تأكيد' }));
    await within(dialog).findByText('Zx8c-Vb2n-Mm4k');
    vi.spyOn(navigator.clipboard, 'writeText').mockRejectedValue(new Error('denied'));
    await u.click(within(dialog).getByRole('button', { name: 'نسخ' }));
    expect(await within(dialog).findByText(/تعذّر النسخ/)).toBeInTheDocument();
    await u.click(within(dialog).getByRole('button', { name: 'تم' }));
    await waitFor(() => expect(screen.queryByText('Zx8c-Vb2n-Mm4k')).not.toBeInTheDocument());
  });

  it('reactivates, and keeps the dialog open when the server refuses', async () => {
    api.on('GET /api/v1/users/7/', () => json(200, account({ is_active: false })));
    api.on('POST /api/v1/users/7/reactivate/', () => json(403, REFUSED));
    goto('/admin/users/7');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'إعادة تفعيل الحساب' }));
    const dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('button', { name: 'تأكيد' }));
    expect(await within(dialog).findByRole('alert')).toBeInTheDocument();

    api.on('POST /api/v1/users/7/reactivate/', () => json(200, account()));
    await u.click(within(dialog).getByRole('button', { name: 'تأكيد' }));
    expect(await screen.findByRole('button', { name: 'إيقاف الحساب' })).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('أُعيد تفعيل الحساب.');
  });

  it('shows refusals on the details and roles forms', async () => {
    api.on('PATCH /api/v1/users/7/', () => json(403, REFUSED));
    api.on('PUT /api/v1/access/users/7/roles/', () => json(403, REFUSED));
    goto('/admin/users/7');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'حفظ التغييرات' }));
    await screen.findByRole('alert');
    await u.click(await screen.findByRole('button', { name: 'حفظ الأدوار' }));
    await waitFor(() => expect(screen.getAllByRole('alert')).toHaveLength(2));
  });

  it('refreshes who I am after I edit my own account', async () => {
    const mine = account({ id: 1, username: 'admin1', display_name: 'مدير', roles: [] });
    api.on('GET /api/v1/users/1/', () => json(200, mine));
    api.on('PATCH /api/v1/users/1/', () => json(200, mine));
    api.on('PUT /api/v1/access/users/1/roles/', () => json(200, { roles: [] }));
    goto('/admin/users/1');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'حفظ التغييرات' }));
    await waitFor(() => expect(api.called('GET /api/v1/auth/me/')).toHaveLength(2));
    await u.click(screen.getByRole('button', { name: 'حفظ الأدوار' }));
    await waitFor(() => expect(api.called('GET /api/v1/auth/me/')).toHaveLength(3));
  });
});

describe('a role beyond what I hold', () => {
  it('cannot be changed or deleted', async () => {
    api.signedIn({ ...ME, permissions: ['admin.roles.manage'] });
    api.on('GET /api/v1/access/permissions/', () =>
      json(200, [{ code: 'lab.access', module: 'other', label_en: 'Lab', label_ar: 'المختبر' }]),
    );
    api.on('GET /api/v1/access/roles/11/', () =>
      json(200, {
        id: 11,
        key: '',
        name_en: 'Lab',
        name_ar: 'المخبر',
        description: '',
        is_seeded: false,
        legacy_key: '',
        permissions: ['lab.access'],
        user_count: 0,
      }),
    );
    goto('/admin/roles/11');
    renderApp(<App />);
    expect(await screen.findByRole('button', { name: 'حفظ الدور' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'حذف الدور' })).toBeDisabled();
    // A module without a label shows its key.
    expect(screen.getByRole('group', { name: 'other' })).toBeInTheDocument();
  });
});
