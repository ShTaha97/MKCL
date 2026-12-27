// D-035: Playwright runs against the Vite dev server and the Docker backend, in Arabic and English.
// Run it through the `pnpm e2e*` scripts, which put the browsers on F:.
import { defineConfig, devices } from '@playwright/test';

import type { LangOptions } from './e2e/options.ts';

const BASE_URL = 'http://127.0.0.1:5173';
const isCI = Boolean(process.env.CI);

export default defineConfig<LangOptions>({
  testDir: 'e2e',
  fullyParallel: true,
  forbidOnly: isCI,
  retries: isCI ? 2 : 0,
  // Two parallel browsers are stable on the dev machine since the health check reuses its S3
  // client (P0-T07 fix). Raise this on CI or faster machines.
  workers: 2,
  reporter: [['list'], ['html', { open: 'never', outputFolder: 'playwright-report' }]],
  outputDir: 'test-results',
  // The Phase 1 journeys sign in several times; each password hash costs seconds in Docker.
  timeout: 60_000,
  globalSetup: './e2e/global-setup.ts',
  // No OS suffix: the committed baselines are rendered on Windows only for now.
  snapshotPathTemplate: '{testDir}/__screenshots__/{projectName}/{testFilePath}/{arg}{ext}',
  expect: {
    // A little headroom over the 5 s default for the Docker backend on Windows.
    timeout: 8_000,
    toHaveScreenshot: { maxDiffPixelRatio: 0.01, animations: 'disabled', caret: 'hide' },
  },
  use: {
    baseURL: BASE_URL,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    reducedMotion: 'reduce',
    timezoneId: 'Asia/Riyadh',
  },
  projects: [
    { name: 'ar-rtl', use: { ...devices['Desktop Chrome'], lang: 'ar', locale: 'ar-SA' } },
    { name: 'en-ltr', use: { ...devices['Desktop Chrome'], lang: 'en', locale: 'en-US' } },
  ],
  webServer: {
    command: 'pnpm dev',
    url: BASE_URL,
    reuseExistingServer: !isCI,
    timeout: 60_000,
  },
});
