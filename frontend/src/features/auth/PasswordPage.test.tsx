// P1-T09: changing a password (spec §3.4, D-045). Written first, by Opus.
// Route /password. Forced mode (must_change_password): heading
// "غيّر كلمة المرور المؤقتة", no way around it but signing out. Normal mode: heading
// "تغيير كلمة المرور", reached from the account menu. Both POST
// /api/v1/auth/password/ {current_password, new_password}.
import { screen, waitFor } from '@testing-library/react';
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
  goto('/password');
});

afterEach(async () => {
  vi.unstubAllGlobals();
  await setLanguage('ar');
});

async function fillForm(current: string, next: string, confirm: string) {
  const u = userEvent.setup();
  await u.type(await screen.findByLabelText('كلمة المرور الحالية'), current);
  await u.type(screen.getByLabelText('كلمة المرور الجديدة'), next);
  await u.type(screen.getByLabelText('تأكيد كلمة المرور الجديدة'), confirm);
  await u.click(screen.getByRole('button', { name: 'حفظ كلمة المرور' }));
}

describe('PasswordPage', () => {
  it('forces a temporary password to be changed first', async () => {
    api.signedIn(user({ must_change_password: true, permissions: ['barcode.access'] }));
    goto('/');
    renderApp(<App />);
    expect(
      await screen.findByRole('heading', { name: 'غيّر كلمة المرور المؤقتة' }),
    ).toBeInTheDocument();
    expect(window.location.pathname).toBe('/password');
    expect(screen.queryByRole('navigation', { name: 'القائمة الرئيسية' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'تسجيل الخروج' })).toBeInTheDocument();
  });

  it('refuses a confirmation that does not match, without asking the server', async () => {
    api.signedIn(user({ must_change_password: true }));
    renderApp(<App />);
    await fillForm('Temp-Pass-1234', 'Granite-Slab-Window-3', 'Granite-Slab-Window-4');
    expect(await screen.findByText('كلمتا المرور غير متطابقتين.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/auth/password/')).toHaveLength(0);
  });

  it('shows the server rules next to the field', async () => {
    api.signedIn(user({ must_change_password: true }));
    api.on('POST /api/v1/auth/password/', () =>
      json(400, {
        code: 'invalid',
        detail: 'x',
        fields: { new_password: [{ code: 'password_too_short', message: 'x' }] },
      }),
    );
    renderApp(<App />);
    await fillForm('Temp-Pass-1234', 'Ab-3xyz', 'Ab-3xyz');
    expect(await screen.findByText('كلمة المرور قصيرة جدًا: 8 أحرف على الأقل.')).toBeInTheDocument();
  });

  it('says when the current password is wrong', async () => {
    api.signedIn(user());
    api.on('POST /api/v1/auth/password/', () =>
      json(400, {
        code: 'invalid',
        detail: 'x',
        fields: { current_password: [{ code: 'wrong_password', message: 'x' }] },
      }),
    );
    renderApp(<App />);
    await fillForm('not-it', 'Granite-Slab-Window-3', 'Granite-Slab-Window-3');
    expect(await screen.findByText('كلمة المرور الحالية غير صحيحة.')).toBeInTheDocument();
  });

  it('after a forced change, continues into the app', async () => {
    const before = user({ must_change_password: true, permissions: ['barcode.access'] });
    const after = { ...before, must_change_password: false };
    api.signedIn(before);
    api.on('POST /api/v1/auth/password/', (call) => {
      expect(call.body).toEqual({
        current_password: 'Temp-Pass-1234',
        new_password: 'Granite-Slab-Window-3',
      });
      api.signedIn(after);
      return json(200, after);
    });
    renderApp(<App />);
    await fillForm('Temp-Pass-1234', 'Granite-Slab-Window-3', 'Granite-Slab-Window-3');
    await waitFor(() => expect(window.location.pathname).toBe('/'));
    expect(await screen.findByRole('navigation', { name: 'القائمة الرئيسية' })).toBeInTheDocument();
  });

  it('is an ordinary screen for a voluntary change', async () => {
    api.signedIn(user({ permissions: ['barcode.access'] }));
    api.on('POST /api/v1/auth/password/', () => json(200, user()));
    renderApp(<App />);
    expect(await screen.findByRole('heading', { name: 'تغيير كلمة المرور' })).toBeInTheDocument();
    expect(screen.getByRole('navigation', { name: 'القائمة الرئيسية' })).toBeInTheDocument();
    await fillForm('Sand-Dune-Tower-7', 'Granite-Slab-Window-3', 'Granite-Slab-Window-3');
    expect(await screen.findByRole('status')).toHaveTextContent('تم تغيير كلمة المرور.');
  });

  it('explains the rules before typing', async () => {
    api.signedIn(user({ must_change_password: true }));
    renderApp(<App />);
    expect(await screen.findByText(/8.*200/)).toBeInTheDocument();
  });
});
