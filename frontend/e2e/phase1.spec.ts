// P1-T11: Phase 1 acceptance, end to end against the real backend (D-077..D-079).
// Written first, by Opus. Runs in both projects (ar-rtl, en-ltr). Accounts come from
// `manage.py e2e_seed` (global-setup); people added here are named e2e_u<lang><time>.
// Every write goes through the Vite proxy with the app's own headers, so the CSRF
// token, the Origin check and X-MKCL are proven end to end (P1-T07 note).
import type { Browser, Page } from '@playwright/test';

import { account } from './accounts.ts';
import { expect, test, type Strings } from './fixtures';

const TEMPORARY = /^[A-Za-z0-9]{4}-[A-Za-z0-9]{4}-[A-Za-z0-9]{4}$/;
const NEW_PASSWORD = 'Granite-Slab-Window-3';

async function fillSignIn(page: Page, strings: Strings, login: string, password: string) {
  await page.getByLabel(strings.auth.login.identifier).fill(login);
  await page.getByLabel(strings.auth.login.password, { exact: true }).fill(password);
  await page.getByRole('button', { name: strings.auth.login.submit }).click();
}

/** A second person on another computer: own cookies, same language. */
async function otherBrowser(browser: Browser, lang: string, baseURL: string | undefined) {
  const context = await browser.newContext({ baseURL, locale: lang === 'ar' ? 'ar-SA' : 'en-US' });
  await context.addInitScript((language) => {
    // about:blank has no storage.
    if (location.protocol.startsWith('http')) localStorage.setItem('mkcl.lang', language);
  }, lang);
  const errors: string[] = [];
  context.on('weberror', (webError) => errors.push(webError.error().message));
  return { context, page: await context.newPage(), errors };
}

test.describe('signed out', () => {
  test.use({ account: null });

  test('a visitor lands on the sign-in page with a clean console (D-079)', async ({
    page,
    strings,
  }) => {
    await page.goto('/notifications');
    await expect(page).toHaveURL(/\/login$/);
    await expect(page.getByRole('heading', { name: strings.auth.login.title })).toBeVisible();
  });

  test.describe(() => {
    // Chromium itself logs the expected 400 from the sign-in request.
    test.use({ allowedConsoleErrors: [/status of 400/] });

    test('a wrong password gets the one generic error', async ({ page, strings }) => {
      await page.goto('/login');
      // A new unknown name each run, so neither the seeded accounts nor this name lock out.
      await fillSignIn(page, strings, `e2e_nobody${String(Date.now())}`, 'not-the-password');
      await expect(page.getByRole('alert')).toContainText(strings.errors.invalid_credentials);
    });
  });

  test('the admin signs in through the form, chooses a section and signs out', async ({
    page,
    strings,
  }) => {
    const admin = account('admin');
    await page.goto('/login');
    await fillSignIn(page, strings, admin.username, admin.password);

    await expect(page.getByRole('heading', { name: strings.sections.heading })).toBeVisible();
    await page.getByRole('button', { name: strings.sections.barcode.name }).click();

    const nav = page.getByRole('navigation', { name: strings.nav.label });
    await expect(nav.getByRole('link', { name: strings.nav.users })).toBeVisible();
    await nav.getByRole('button', { name: strings.nav.signOut }).click();
    await expect(page.getByRole('heading', { name: strings.auth.login.title })).toBeVisible();

    await page.goto('/');
    await expect(page).toHaveURL(/\/login$/);
  });
});

test.describe('the admin manages a new colleague', () => {
  test.use({ account: 'admin' });

  test('add, first sign-in with a temporary password, then suspension', async ({
    page,
    browser,
    lang,
    strings,
    baseURL,
  }) => {
    // Two browsers and four password hashes: past the default minute on a busy machine.
    test.slow();
    const username = `e2e_u${lang}${String(Date.now()).slice(-9)}`;
    const displayName = `E2E ${username}`;

    // The admin holds both sections, so the chooser comes first.
    await page.goto('/');
    await page.getByRole('button', { name: strings.sections.barcode.name }).click();
    await page
      .getByRole('navigation', { name: strings.nav.label })
      .getByRole('link', { name: strings.nav.users })
      .click();

    // Add the colleague with the barcode manager role; the password is shown once.
    await page.getByRole('button', { name: strings.admin.users.add }).click();
    const dialog = page.getByRole('dialog');
    await dialog.getByLabel(strings.admin.users.username).fill(username);
    await dialog.getByLabel(strings.admin.users.displayName).fill(displayName);
    await dialog
      .getByRole('checkbox', {
        name: lang === 'ar' ? 'الباركود: مدير' : 'Barcode: manager',
        exact: true,
      })
      .check();
    await dialog.getByRole('button', { name: strings.admin.users.create }).click();
    const temporary = (await dialog.getByText(TEMPORARY).textContent())?.trim() ?? '';
    expect(temporary).toMatch(TEMPORARY);
    await dialog.getByRole('button', { name: strings.admin.password.done }).click();
    await expect(dialog).toBeHidden();

    // The colleague signs in elsewhere and must choose their own password first.
    const colleague = await otherBrowser(browser, lang, baseURL);
    await colleague.page.goto('/login');
    await fillSignIn(colleague.page, strings, username, temporary);
    await expect(
      colleague.page.getByRole('heading', { name: strings.auth.password.forcedTitle }),
    ).toBeVisible();
    await colleague.page.getByLabel(strings.auth.password.current, { exact: true }).fill(temporary);
    await colleague.page.getByLabel(strings.auth.password.new, { exact: true }).fill(NEW_PASSWORD);
    await colleague.page
      .getByLabel(strings.auth.password.confirm, { exact: true })
      .fill(NEW_PASSWORD);
    await colleague.page.getByRole('button', { name: strings.auth.password.save }).click();

    // One section: straight in, with no admin items.
    const theirNav = colleague.page.getByRole('navigation', { name: strings.nav.label });
    // Saving hashes the new password (and checks the old one): slow on a busy machine.
    await expect(theirNav.getByRole('link', { name: strings.nav.home })).toBeVisible({
      timeout: 30_000,
    });
    await expect(colleague.page).toHaveURL(/\/$/);
    await expect(theirNav.getByRole('link', { name: strings.nav.users })).toHaveCount(0);

    // The admin suspends them; their open session ends at once.
    await page.getByLabel(strings.admin.users.search).fill(username);
    await page.getByRole('link', { name: displayName }).click();
    await page.getByRole('button', { name: strings.admin.users.suspend }).click();
    await page.getByRole('dialog').getByRole('button', { name: strings.common.confirm }).click();
    await expect(page.getByRole('button', { name: strings.admin.users.reactivate })).toBeVisible();

    await colleague.page.reload();
    await expect(colleague.page).toHaveURL(/\/login$/);
    await fillSignIn(colleague.page, strings, username, NEW_PASSWORD);
    await expect(colleague.page.getByRole('alert')).toContainText(
      strings.errors.invalid_credentials,
    );

    expect(colleague.errors).toEqual([]);
    await colleague.context.close();
  });
});

test.describe('request guards, end to end (D-060, D-061)', () => {
  test.use({ account: 'barcode' });

  test('writes without the app header, the CSRF token or our Origin are refused', async ({
    page,
    context,
    baseURL,
  }) => {
    await page.goto('/');
    const token = (await context.cookies()).find((c) => c.name === 'csrftoken')?.value ?? '';
    const origin = baseURL ?? '';
    const logout = (headers: Record<string, string>) =>
      page.request.post('/api/v1/auth/logout/', { headers });

    const noHeader = await logout({ 'X-CSRFToken': token, Origin: origin });
    expect(noHeader.status()).toBe(403);
    expect(((await noHeader.json()) as { code: string }).code).toBe('request_refused');

    const noToken = await logout({ 'X-MKCL': '1', Origin: origin });
    expect(noToken.status()).toBe(403);
    expect(((await noToken.json()) as { code: string }).code).toBe('csrf_failed');

    const elsewhere = await logout({
      'X-CSRFToken': token,
      'X-MKCL': '1',
      Origin: 'https://evil.example',
    });
    expect(elsewhere.status()).toBe(403);

    // None of them signed the person out.
    expect((await page.request.get('/api/v1/auth/me/')).status()).toBe(200);
  });
});
