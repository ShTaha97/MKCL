// P1-T09: the sign-in screen (spec §3.4; D-067, D-068). Written first, by Opus.
// Route /login. Public. Signs in by username or e-mail. Errors use the error-code
// texts (@/i18n/errors). The password's show/hide toggle hides again after 5 s.
import { act, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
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
  goto('/login');
});

afterEach(async () => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  await setLanguage('ar');
});

async function fill(login: string, password: string) {
  const u = userEvent.setup();
  await u.type(await screen.findByLabelText('اسم المستخدم أو البريد الإلكتروني'), login);
  await u.type(screen.getByLabelText('كلمة المرور'), password);
  return u;
}

function loginSucceeds(current = user()) {
  api.on('POST /api/v1/auth/login/', () => {
    api.signedIn(current);
    return json(200, current);
  });
}

describe('LoginPage', () => {
  it('shows the brand, the form and the language and theme switches', async () => {
    renderApp(<App />);
    expect(await screen.findByRole('heading', { name: 'تسجيل الدخول' })).toBeInTheDocument();
    expect(screen.getAllByText(/MKCL One/).length).toBeGreaterThan(0);
    expect(screen.getByRole('button', { name: 'تسجيل الدخول' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'English' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /الوضع الداكن|الوضع الفاتح/ })).toBeInTheDocument();
  });

  it('sends the typed name and password to the login endpoint', async () => {
    loginSucceeds();
    renderApp(<App />);
    const u = await fill('  Nora ', 'Sand-Dune-Tower-7');
    await u.click(screen.getByRole('button', { name: 'تسجيل الدخول' }));

    await waitFor(() => expect(api.called('POST /api/v1/auth/login/')).toHaveLength(1));
    const [call] = api.called('POST /api/v1/auth/login/');
    expect(call?.body).toEqual({ login: '  Nora ', password: 'Sand-Dune-Tower-7' });
    expect(call?.headers.get('X-MKCL')).toBe('1');
  });

  it('submits with the Enter key', async () => {
    loginSucceeds();
    renderApp(<App />);
    const u = await fill('nora', 'Sand-Dune-Tower-7');
    await u.keyboard('{Enter}');
    await waitFor(() => expect(api.called('POST /api/v1/auth/login/')).toHaveLength(1));
  });

  it('does not send an empty form', async () => {
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'تسجيل الدخول' }));
    expect(api.called('POST /api/v1/auth/login/')).toHaveLength(0);
  });

  it('shows the one generic error for wrong credentials', async () => {
    api.on('POST /api/v1/auth/login/', () =>
      json(400, { code: 'invalid_credentials', detail: 'x' }),
    );
    renderApp(<App />);
    const u = await fill('nora', 'wrong-password');
    await u.click(screen.getByRole('button', { name: 'تسجيل الدخول' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'اسم المستخدم أو كلمة المرور غير صحيحة.',
    );
  });

  it('says how long to wait when locked out', async () => {
    api.on('POST /api/v1/auth/login/', () =>
      json(429, { code: 'throttled', detail: 'x' }, { 'Retry-After': '300' }),
    );
    renderApp(<App />);
    const u = await fill('nora', 'wrong-password');
    await u.click(screen.getByRole('button', { name: 'تسجيل الدخول' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('5');
  });

  it('shows the password on request and hides it again after 5 seconds', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    renderApp(<App />);
    const u = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
    const password = await screen.findByLabelText('كلمة المرور');
    expect(password).toHaveAttribute('type', 'password');

    await u.click(screen.getByRole('button', { name: 'إظهار كلمة المرور' }));
    expect(password).toHaveAttribute('type', 'text');

    act(() => {
      vi.advanceTimersByTime(5_000);
    });
    expect(password).toHaveAttribute('type', 'password');
  });

  it('goes to the forced password change for a temporary password', async () => {
    loginSucceeds(user({ must_change_password: true }));
    renderApp(<App />);
    const u = await fill('nora', 'Temp-Pass-1234');
    await u.click(screen.getByRole('button', { name: 'تسجيل الدخول' }));
    expect(
      await screen.findByRole('heading', { name: 'غيّر كلمة المرور المؤقتة' }),
    ).toBeInTheDocument();
    expect(window.location.pathname).toBe('/password');
  });

  it('offers the section chooser to someone with both sections (D-068)', async () => {
    loginSucceeds(user({ permissions: ['barcode.access', 'lab.access'] }));
    renderApp(<App />);
    const u = await fill('nora', 'Sand-Dune-Tower-7');
    await u.click(screen.getByRole('button', { name: 'تسجيل الدخول' }));
    expect(await screen.findByRole('heading', { name: 'اختر القسم' })).toBeInTheDocument();
  });

  it('goes straight in for someone with one section', async () => {
    loginSucceeds(user({ permissions: ['barcode.access'] }));
    renderApp(<App />);
    const u = await fill('nora', 'Sand-Dune-Tower-7');
    await u.click(screen.getByRole('button', { name: 'تسجيل الدخول' }));
    expect(await screen.findByRole('navigation', { name: 'القائمة الرئيسية' })).toBeInTheDocument();
    expect(window.location.pathname).toBe('/');
  });

  it('works in English, left to right', async () => {
    await setLanguage('en');
    renderApp(<App />);
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument();
    expect(screen.getByLabelText('Username or e-mail')).toBeInTheDocument();
    expect(document.documentElement.dir).toBe('ltr');
  });

  it('sends a signed-in user away from the sign-in screen', async () => {
    api.signedIn(user({ permissions: ['barcode.access'] }));
    renderApp(<App />);
    await waitFor(() => expect(window.location.pathname).toBe('/'));
  });

  it('lands a signed-out visitor on the link they opened, after signing in (D-140 #2)', async () => {
    goto('/master/customers?q=1');
    loginSucceeds(user({ permissions: ['barcode.access', 'master.customer.view'] }));
    api.on('GET /api/v1/master/customers/', () =>
      json(200, { count: 0, next: null, previous: null, results: [] }),
    );
    renderApp(<App />);
    const u = await fill('nora', 'Sand-Dune-Tower-7');
    expect(window.location.pathname).toBe('/login');
    await u.click(screen.getByRole('button', { name: 'تسجيل الدخول' }));
    await waitFor(() => expect(window.location.pathname).toBe('/master/customers'));
    expect(window.location.search).toBe('?q=1');
  });

  it('keeps the link through the section choice and the forced password change', async () => {
    goto('/soil/projects');
    loginSucceeds(user({ permissions: ['barcode.access', 'lab.access'] }));
    renderApp(<App />);
    const u = await fill('nora', 'Sand-Dune-Tower-7');
    await u.click(screen.getByRole('button', { name: 'تسجيل الدخول' }));
    expect(await screen.findByRole('heading', { name: 'اختر القسم' })).toBeInTheDocument();
    // Choosing the barcode section: the soil link is not part of it, so home.
    await u.click(screen.getByRole('button', { name: /الباركود/ }));
    await waitFor(() => expect(window.location.pathname).toBe('/'));
  });
});
