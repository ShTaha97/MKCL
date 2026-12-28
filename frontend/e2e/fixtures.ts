import { test as base, expect, type BrowserContext, type Page } from '@playwright/test';

import ar from '../src/i18n/locales/ar.json' with { type: 'json' };
import en from '../src/i18n/locales/en.json' with { type: 'json' };
import { account, type Account, type AccountName } from './accounts.ts';
import type { LangOptions } from './options.ts';

// Arabic is the source of truth (D-007), so its shape types both languages.
export type Strings = typeof ar;
const LOCALES: Record<LangOptions['lang'], Strings> = { ar, en };

/**
 * Signs the context in the way the app does: CSRF cookie first, then the login POST
 * with the token, the app header (D-061) and the page's own Origin.
 */
export async function signIn(context: BrowserContext, who: Account, origin: string) {
  const request = context.request;
  expect((await request.get('/api/v1/auth/csrf/')).ok()).toBe(true);
  const token = (await context.cookies()).find((c) => c.name === 'csrftoken')?.value ?? '';
  const response = await request.post('/api/v1/auth/login/', {
    data: { login: who.username, password: who.password },
    headers: { 'X-CSRFToken': token, 'X-MKCL': '1', Origin: origin },
  });
  expect(response.status(), await response.text()).toBe(200);
}

/** Collects console errors and uncaught page errors, except the ones a test expects. */
function watchErrors(context: BrowserContext, allowed: RegExp[], errors: string[]) {
  context.on('console', (message) => {
    if (message.type() !== 'error') return;
    const text = message.text();
    if (allowed.some((pattern) => pattern.test(text))) return;
    errors.push(`console.error: ${text}`);
  });
  context.on('weberror', (webError) => {
    errors.push(`pageerror: ${webError.error().message}`);
  });
}

interface Fixtures {
  /** Another person on another computer: own cookies, same language, same error guard. */
  colleague: (name: AccountName) => Promise<Page>;
  strings: Strings;
  initialStorage: undefined;
  account: AccountName | null;
  signedIn: undefined;
  allowedConsoleErrors: RegExp[];
  consoleGuard: undefined;
}

export const test = base.extend<LangOptions & Fixtures>({
  lang: ['ar', { option: true }],

  strings: async ({ lang }, use) => {
    await use(LOCALES[lang]);
  },

  // Every test starts light and in the project language.
  initialStorage: [
    async ({ context, lang }, use) => {
      await context.addInitScript((language) => {
        // about:blank has no storage. Reloads must keep the app's own saved choices.
        if (!location.protocol.startsWith('http')) return;
        if (sessionStorage.getItem('e2e.initialised')) return;
        sessionStorage.setItem('e2e.initialised', '1');
        localStorage.setItem('mkcl.lang', language);
        localStorage.removeItem('mantine-color-scheme-value');
      }, lang);
      await use(undefined);
    },
    { auto: true },
  ],

  // Console errors a test expects, such as Chromium logging an expected 400 response.
  allowedConsoleErrors: [[], { option: true }],

  // Signed in for real through the Vite proxy (D-078), as `account`; null stays signed out.
  account: ['barcode', { option: true }],
  signedIn: [
    async ({ context, account: name, baseURL }, use) => {
      if (name !== null) await signIn(context, account(name), baseURL ?? '');
      await use(undefined);
    },
    { auto: true },
  ],

  colleague: async ({ browser, lang, baseURL, allowedConsoleErrors }, use, testInfo) => {
    // Every person signs in, and each password hash costs seconds in Docker.
    testInfo.slow();
    const errors: string[] = [];
    const contexts: BrowserContext[] = [];
    await use(async (name) => {
      const context = await browser.newContext({
        baseURL,
        locale: lang === 'ar' ? 'ar-SA' : 'en-US',
      });
      contexts.push(context);
      await context.addInitScript((language) => {
        // about:blank has no storage.
        if (location.protocol.startsWith('http')) localStorage.setItem('mkcl.lang', language);
      }, lang);
      watchErrors(context, allowedConsoleErrors, errors);
      await signIn(context, account(name), baseURL ?? '');
      return context.newPage();
    });
    for (const context of contexts) await context.close();
    expect(errors, `A colleague's browser errors:\n${errors.join('\n')}`).toEqual([]);
  },

  // Any console error or uncaught page error fails the test.
  consoleGuard: [
    async ({ context, allowedConsoleErrors }, use) => {
      const errors: string[] = [];
      watchErrors(context, allowedConsoleErrors, errors);
      await use(undefined);
      expect(errors, `Browser errors during the test:\n${errors.join('\n')}`).toEqual([]);
    },
    { auto: true },
  ],
});

export { expect };
