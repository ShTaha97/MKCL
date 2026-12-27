import { test as base, expect } from '@playwright/test';

import ar from '../src/i18n/locales/ar.json' with { type: 'json' };
import en from '../src/i18n/locales/en.json' with { type: 'json' };
import type { LangOptions } from './options.ts';

// Arabic is the source of truth (D-007), so its shape types both languages.
type Strings = typeof ar;
const LOCALES: Record<LangOptions['lang'], Strings> = { ar, en };

interface Fixtures {
  strings: Strings;
  initialStorage: undefined;
  signedIn: undefined;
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

  // P1-T09: the shell needs a signed-in user. Until P1-T11 signs in for real against the
  // backend, the smoke suite stands in a user for /auth/me and the unread count; everything
  // else (health, the proxy) is real.
  signedIn: [
    async ({ context }, use) => {
      await context.route('**/api/v1/auth/me/', (route) =>
        route.fulfill({
          json: {
            id: 1,
            username: 'e2e',
            display_name: 'E2E',
            email: 'e2e@example.com',
            is_admin: false,
            must_change_password: false,
            permissions: ['barcode.access'],
          },
        }),
      );
      await context.route('**/api/v1/notifications/unread-count/', (route) =>
        route.fulfill({ json: { unread: 0 } }),
      );
      await use(undefined);
    },
    { auto: true },
  ],

  // Any console error or uncaught page error fails the test.
  consoleGuard: [
    async ({ context }, use) => {
      const errors: string[] = [];
      context.on('console', (message) => {
        if (message.type() === 'error') errors.push(`console.error: ${message.text()}`);
      });
      context.on('weberror', (webError) => {
        errors.push(`pageerror: ${webError.error().message}`);
      });
      await use(undefined);
      expect(errors, `Browser errors during the test:\n${errors.join('\n')}`).toEqual([]);
    },
    { auto: true },
  ],
});

export { expect };
