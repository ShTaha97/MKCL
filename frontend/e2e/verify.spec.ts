// P4: the public page behind the QR code, `/mkcl-lab/v.php?n=<token>` (D-013, D-121), as
// someone who is not signed in. The page is Arabic in both projects.
import type { Page } from '@playwright/test';

import { makeReport, post, reportToken, uploadPdf, writeHeaders, type Report } from './api';
import { expect, test } from './fixtures';

const verifyUrl = (token: string) => `/mkcl-lab/v.php?n=${token}`;
const FOUND = 'تقرير صادر ومعتمد من شركة مجاز الخليج المحدودة';
const NOT_FOUND = 'لم نجد تقريرًا معتمدًا بهذا الرمز.';

test.use({
  account: null,
  // Chromium itself logs the not-found page's status.
  allowedConsoleErrors: [/status of 404/],
});

/** An uploaded report, taken through final approval when asked. */
async function prepare(
  colleague: (name: 'barcode' | 'engineer' | 'final') => Promise<Page>,
  { approve }: { approve: boolean },
): Promise<{ report: Report; final: Page }> {
  const manager = await colleague('barcode');
  const engineer = await colleague('engineer');
  const final = await colleague('final');
  // A first request per person gives the API helpers their page and cookies.
  const report = await makeReport(manager, final);
  await uploadPdf(engineer, report);
  if (approve) {
    const url = `/api/v1/barcode/reports/${String(report.id)}`;
    expect((await post(manager, `${url}/send/`)).status()).toBe(200);
    expect((await post(final, `${url}/final-approve/`)).status()).toBe(200);
  }
  return { report, final };
}

test('an approved report is confirmed, without personal data', async ({ page, colleague }) => {
  const { report } = await prepare(colleague, { approve: true });
  const token = reportToken(report.number);

  const response = await page.goto(verifyUrl(token));
  expect(response?.status()).toBe(200);
  await expect(page.getByRole('status')).toContainText(FOUND);
  await expect(page.getByText(report.number)).toBeVisible();
  await expect(page.getByText(report.customer.name)).toBeVisible();
  const html = await page.content();
  // No mobile number and no staff account on a public page.
  expect(html).not.toMatch(/\b00\d{8}\b/);
  expect(html).not.toContain('e2e_');

  const link = page.getByRole('link', { name: 'عرض التقرير المعتمد' });
  const file = await page.request.get(`/mkcl-lab/v.php${(await link.getAttribute('href')) ?? ''}`);
  expect(file.status()).toBe(200);
  expect(file.headers()['content-type']).toContain('application/pdf');
  expect((await file.body()).subarray(0, 5).toString()).toBe('%PDF-');
});

test('a report not yet approved is not found; a deleted one stops resolving', async ({
  page,
  colleague,
}) => {
  const waiting = await prepare(colleague, { approve: false });
  const early = await page.goto(verifyUrl(reportToken(waiting.report.number)));
  expect(early?.status()).toBe(404);
  await expect(page.getByRole('alert')).toHaveText(NOT_FOUND);
  await expect(page.getByText(waiting.report.customer.name)).toHaveCount(0);

  const { report, final } = await prepare(colleague, { approve: true });
  const token = reportToken(report.number);
  expect((await page.goto(verifyUrl(token)))?.status()).toBe(200);
  const deleted = await final.request.delete(`/api/v1/barcode/reports/${String(report.id)}/`, {
    headers: await writeHeaders(final),
  });
  expect(deleted.ok()).toBe(true);
  expect((await page.goto(verifyUrl(token)))?.status()).toBe(404);
  await expect(page.getByRole('alert')).toHaveText(NOT_FOUND);
});

for (const [kind, token] of [
  ['unknown', '0123456789abcdef0123'],
  ['malformed', 'not-a-code'],
] as const) {
  test(`a code that is ${kind} shows the not-found page`, async ({ page }) => {
    const response = await page.goto(verifyUrl(token));
    expect(response?.status()).toBe(404);
    await expect(page.getByRole('alert')).toHaveText(NOT_FOUND);
    await expect(page.getByRole('link')).toHaveCount(0);
  });
}
