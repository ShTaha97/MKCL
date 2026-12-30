// P1-T09: routing guards, the section chooser and the app shell (D-065, D-068).
// Written first, by Opus.
// - Not signed in: every route but /login goes to /login.
// - Section: "barcode" (barcode.access) or "lab" (lab.access), kept in
//   sessionStorage "mkcl.section". With both and none chosen -> /choose.
// - The shell's menu (navigation "القائمة الرئيسية") shows "الرئيسية", the
//   chosen section's items, the admin items the user may use
//   (admin.users.manage "المستخدمون", admin.roles.manage "الأدوار والصلاحيات",
//   admin.audit.view "سجل التدقيق"), and "تغيير كلمة المرور" and "تسجيل الخروج".
//   "تبديل القسم" appears only for people with both sections.
// - The header has the notifications link: "الإشعارات" or "الإشعارات (n)".
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { focusManager } from '@tanstack/react-query';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json, user } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

let api: FakeApi;

beforeEach(() => {
  api = new FakeApi();
  api.install();
  sessionStorage.clear();
  goto('/');
});

afterEach(async () => {
  vi.unstubAllGlobals();
  await setLanguage('ar');
});

async function menu() {
  return within(await screen.findByRole('navigation', { name: 'القائمة الرئيسية' }));
}

describe('route guard', () => {
  it('sends a visitor who is not signed in to the sign-in screen', async () => {
    renderApp(<App />);
    expect(await screen.findByRole('heading', { name: 'تسجيل الدخول' })).toBeInTheDocument();
    expect(window.location.pathname).toBe('/login');
  });

  it('also treats a 403 not_authenticated from /auth/me as signed out', async () => {
    api.on('GET /api/v1/auth/me/', () => json(403, { code: 'not_authenticated', detail: '' }));
    renderApp(<App />);
    expect(await screen.findByRole('heading', { name: 'تسجيل الدخول' })).toBeInTheDocument();
  });

  it('sends a visitor to sign-in from any deep link', async () => {
    goto('/notifications');
    renderApp(<App />);
    await waitFor(() => expect(window.location.pathname).toBe('/login'));
  });
});

describe('section chooser (D-068)', () => {
  it('asks once, then remembers the choice for the session', async () => {
    api.signedIn(user({ permissions: ['barcode.access', 'lab.access'] }));
    renderApp(<App />);
    expect(await screen.findByRole('heading', { name: 'اختر القسم' })).toBeInTheDocument();
    const u = userEvent.setup();
    await u.click(screen.getByRole('button', { name: /المختبر الداخلي/ }));
    expect(sessionStorage.getItem('mkcl.section')).toBe('lab');
    expect(await menu()).toBeTruthy();
    expect(window.location.pathname).toBe('/');
  });

  it('lets people with both sections switch', async () => {
    sessionStorage.setItem('mkcl.section', 'barcode');
    api.signedIn(user({ permissions: ['barcode.access', 'lab.access'] }));
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click((await menu()).getByRole('link', { name: 'تبديل القسم' }));
    expect(await screen.findByRole('heading', { name: 'اختر القسم' })).toBeInTheDocument();
  });

  it('does not offer a switch to people with one section', async () => {
    api.signedIn(user({ permissions: ['barcode.access'] }));
    renderApp(<App />);
    expect((await menu()).queryByRole('link', { name: 'تبديل القسم' })).not.toBeInTheDocument();
  });

  it('ignores a remembered section the user may no longer use', async () => {
    sessionStorage.setItem('mkcl.section', 'lab');
    api.signedIn(user({ permissions: ['barcode.access'] }));
    renderApp(<App />);
    await menu();
    expect(sessionStorage.getItem('mkcl.section')).toBe('barcode');
  });

  it('returns to the deep link asked for once the section is chosen', async () => {
    goto('/master/customers?q=%D8%B3%D8%A7%D9%84%D9%85');
    api.signedIn(user({ permissions: ['barcode.access', 'lab.access'] }));
    renderApp(<App />);
    expect(await screen.findByRole('heading', { name: 'اختر القسم' })).toBeInTheDocument();
    expect(window.location.pathname).toBe('/choose');
    const u = userEvent.setup();
    await u.click(screen.getByRole('button', { name: /المختبر الداخلي/ }));
    await waitFor(() => expect(window.location.pathname).toBe('/master/customers'));
    expect(window.location.search).toBe('?q=%D8%B3%D8%A7%D9%84%D9%85');
    expect(sessionStorage.getItem('mkcl.section')).toBe('lab');
  });

  it('reaches a section screen only through that section', async () => {
    goto('/soil/projects');
    api.signedIn(user({ permissions: ['barcode.access', 'lab.access', 'lab.soil.view'] }));
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: /الباركود/ }));
    // The barcode section has no soil screens: its home instead.
    await waitFor(() => expect(window.location.pathname).toBe('/'));
    expect(sessionStorage.getItem('mkcl.section')).toBe('barcode');
  });

  it('opens a lab deep link after choosing the lab', async () => {
    goto('/soil/projects');
    api.signedIn(user({ permissions: ['barcode.access', 'lab.access', 'lab.soil.view'] }));
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: /المختبر الداخلي/ }));
    await waitFor(() => expect(window.location.pathname).toBe('/soil/projects'));
  });

  it('shows home to someone with neither section', async () => {
    api.signedIn(user({ permissions: ['admin.audit.view'] }));
    renderApp(<App />);
    expect((await menu()).getByRole('link', { name: 'الرئيسية' })).toBeInTheDocument();
  });
});

describe('menu by permission', () => {
  it('shows only the admin items the user may use', async () => {
    api.signedIn(user({ permissions: ['barcode.access', 'admin.audit.view'] }));
    renderApp(<App />);
    const nav = await menu();
    expect(nav.getByText('سجل التدقيق')).toBeInTheDocument();
    expect(nav.queryByText('المستخدمون')).not.toBeInTheDocument();
    expect(nav.queryByText('الأدوار والصلاحيات')).not.toBeInTheDocument();
  });

  it('shows every admin item to an admin', async () => {
    api.signedIn(
      user({
        is_admin: true,
        permissions: [
          'barcode.access',
          'lab.access',
          'admin.users.manage',
          'admin.roles.manage',
          'admin.audit.view',
        ],
      }),
    );
    sessionStorage.setItem('mkcl.section', 'barcode');
    renderApp(<App />);
    const nav = await menu();
    for (const label of ['المستخدمون', 'الأدوار والصلاحيات', 'سجل التدقيق']) {
      expect(nav.getByText(label)).toBeInTheDocument();
    }
  });

  it('always offers the account items', async () => {
    api.signedIn(user({ permissions: ['barcode.access'] }));
    renderApp(<App />);
    const nav = await menu();
    expect(nav.getByRole('link', { name: 'تغيير كلمة المرور' })).toBeInTheDocument();
    expect(nav.getByRole('button', { name: 'تسجيل الخروج' })).toBeInTheDocument();
  });

  it('greets the user by display name', async () => {
    api.signedIn(user({ permissions: ['barcode.access'] }));
    renderApp(<App />);
    expect(await screen.findByText(/نورة/)).toBeInTheDocument();
  });
});

describe('sign out', () => {
  it('ends the session and returns to sign-in', async () => {
    api.signedIn(user({ permissions: ['barcode.access'] }));
    api.on('POST /api/v1/auth/logout/', () => {
      api.on('GET /api/v1/auth/me/', () => json(403, { code: 'not_authenticated' }));
      return json(204);
    });
    sessionStorage.setItem('mkcl.section', 'barcode');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click((await menu()).getByRole('button', { name: 'تسجيل الخروج' }));
    expect(await screen.findByRole('heading', { name: 'تسجيل الدخول' })).toBeInTheDocument();
    expect(api.called('POST /api/v1/auth/logout/')).toHaveLength(1);
    expect(sessionStorage.getItem('mkcl.section')).toBeNull();
  });
});

describe('notifications badge (D-065)', () => {
  it('shows the unread count, and nothing when there are none', async () => {
    let unread = 3;
    api.on('GET /api/v1/notifications/unread-count/', () => json(200, { unread }));
    api.signedIn(user({ permissions: ['barcode.access'] }));
    renderApp(<App />);
    expect(await screen.findByRole('link', { name: 'الإشعارات (3)' })).toBeInTheDocument();

    unread = 0;
    act(() => {
      focusManager.setFocused(false);
      focusManager.setFocused(true);
    });
    expect(await screen.findByRole('link', { name: 'الإشعارات' })).toBeInTheDocument();
  });

  it('refreshes when the user comes back to the tab, and never polls', async () => {
    api.signedIn(user({ permissions: ['barcode.access'] }));
    renderApp(<App />);
    await screen.findByRole('link', { name: 'الإشعارات' });
    const before = api.called('GET /api/v1/notifications/unread-count/').length;

    await new Promise((resolve) => setTimeout(resolve, 300));
    expect(api.called('GET /api/v1/notifications/unread-count/')).toHaveLength(before);

    act(() => {
      focusManager.setFocused(false);
      focusManager.setFocused(true);
    });
    await waitFor(() =>
      expect(api.called('GET /api/v1/notifications/unread-count/').length).toBeGreaterThan(before),
    );
  });
});
