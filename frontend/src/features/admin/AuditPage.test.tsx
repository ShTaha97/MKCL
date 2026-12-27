// P1-T10: the audit log viewer (D-052..D-054, D-071). Written first, by Opus.
// /admin/audit (admin.audit.view): newest first, paged by the server (?page=).
// Each row: date-time (Latin digits), who (actor_label, or «النظام» when empty), what
// (a translated action label; unknown codes shown as the code), and the target.
// «النوع» filters by action group -> ?action=<prefix> («تسجيل الدخول وكلمات المرور»
// auth., «الحسابات» accounts., «الأدوار والصلاحيات» access., «الأسرار» secrets.).
// «التالي» / «السابق» move between pages. «التفاصيل» on a row shows before/after.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import { adminApi, ME } from './adminFixtures';

function event(overrides: Record<string, unknown> = {}) {
  return {
    id: 50,
    at: '2026-12-27T09:30:00+03:00',
    actor_id: 1,
    actor_label: 'admin1',
    action: 'accounts.user.updated',
    target_type: 'accounts.user',
    target_id: '7',
    before: { display_name: 'نورة السالم' },
    after: { display_name: 'نورة' },
    ip: '10.0.0.5',
    meta: {},
    ...overrides,
  };
}

let api: FakeApi;

beforeEach(() => {
  api = adminApi(new FakeApi());
  api.on('GET /api/v1/audit/events/', (call) =>
    call.query.get('page') === '2'
      ? json(200, {
          count: 51,
          next: null,
          previous: '/api/v1/audit/events/',
          results: [event({ id: 1, action: 'auth.logout' })],
        })
      : json(200, {
          count: 51,
          next: '/api/v1/audit/events/?page=2',
          previous: null,
          results: [
            event(),
            event({ id: 49, actor_id: null, actor_label: '', action: 'something.new' }),
          ],
        }),
  );
  api.install();
  goto('/admin/audit');
});

afterEach(async () => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
  await setLanguage('ar');
});

describe('AuditPage', () => {
  it('lists events with readable labels and Latin digits', async () => {
    renderApp(<App />);
    expect(await screen.findByRole('heading', { name: 'سجل التدقيق' })).toBeInTheDocument();
    expect(await screen.findByText('تعديل بيانات حساب')).toBeInTheDocument();
    expect(screen.getAllByText(/2026-12-27 09:30/).length).toBeGreaterThan(0);
    expect(screen.getByText('admin1')).toBeInTheDocument();
    expect(screen.getByText('النظام')).toBeInTheDocument();
    expect(screen.getByText('something.new')).toBeInTheDocument();
  });

  it('filters by action group', async () => {
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('combobox', { name: 'النوع' }));
    await u.click(await screen.findByRole('option', { name: 'الحسابات' }));
    await waitFor(() =>
      expect(
        api.called('GET /api/v1/audit/events/').some((c) => c.query.get('action') === 'accounts.'),
      ).toBe(true),
    );
  });

  it('pages through the log', async () => {
    renderApp(<App />);
    const u = userEvent.setup();
    expect(await screen.findByRole('button', { name: 'السابق' })).toBeDisabled();
    await u.click(screen.getByRole('button', { name: 'التالي' }));
    expect(await screen.findByText('تسجيل خروج')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'التالي' })).toBeDisabled();
  });

  it('shows before and after on request', async () => {
    renderApp(<App />);
    const u = userEvent.setup();
    const row = (await screen.findByText('تعديل بيانات حساب')).closest('[data-audit-row]');
    expect(row).not.toBeNull();
    await u.click(within(row as HTMLElement).getByRole('button', { name: 'التفاصيل' }));
    expect(await screen.findByText(/نورة السالم/)).toBeInTheDocument();
  });

  it('is refused without the permission', async () => {
    api.signedIn({ ...ME, permissions: ['barcode.access'] });
    renderApp(<App />);
    expect(await screen.findByText('ليست لديك صلاحية لفتح هذه الشاشة.')).toBeInTheDocument();
    expect(api.called('GET /api/v1/audit/events/')).toHaveLength(0);
  });
});
