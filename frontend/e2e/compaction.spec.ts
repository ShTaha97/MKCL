// P10 phase end: trial compaction «الدمك». The lab manager registers a request, marks it paid
// and assigns it to themself (a compaction technician), enters the record and two points on
// the iPad screen (one FAIL, one PASS, each with a photo), sends it for checking and checks
// it; the lab executive gives the final approval, and the F08 report loses its «مسودة»
// watermark. A trip contract with a sample test creates its linked sample «ضمن العقد».
import type { APIResponse } from '@playwright/test';

import { makeCustomer } from './api';
import { expect, test, type Strings } from './fixtures';

const API = '/api/v1/compaction/';
// A valid 1×1 PNG: the point photos.
const PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==',
  'base64',
);

test.use({ account: 'lab' });

function fill(text: string, values: Record<string, string | number>): string {
  return text.replace(/\{\{(\w+)\}\}/g, (_, name: string) => String(values[name] ?? ''));
}

async function ok<T>(response: APIResponse): Promise<T> {
  expect(response.ok(), `${response.url()}: ${await response.text()}`).toBe(true);
  return (await response.json()) as T;
}

test('a trial compaction request from registration to the approved F08 report', async ({
  page,
  colleague,
  strings,
}) => {
  test.setTimeout(300_000);
  const text: Strings['compaction'] = strings.compaction;
  const customer = await makeCustomer(page);
  const me = await ok<{ display_name: string; username: string }>(
    await page.request.get('/api/v1/auth/me/'),
  );

  // Registration (95% by default), as a trial record.
  await page.goto('/compaction/new');
  await page.getByRole('combobox', { name: text.form.customer }).fill(customer.name);
  await page.getByRole('option', { name: `${customer.name} (${customer.code})` }).click();
  await page.getByLabel(text.form.project_text, { exact: true }).fill('فيلا تجريبية');
  await page.getByRole('checkbox', { name: text.form.trial }).check();
  await page.getByRole('button', { name: text.form.submit, exact: true }).click();
  await expect(page).toHaveURL(/\/compaction\/\d+$/);
  const id = Number(new URL(page.url()).pathname.split('/').at(-1));
  const { number } = await ok<{ number: string }>(await page.request.get(`${API}${String(id)}/`));
  await expect(page.getByText(text.states.new, { exact: true })).toBeVisible();

  // Paid, then assigned to the lab manager, who also tests.
  await page.getByText(text.pay.paid, { exact: true }).click();
  await expect(page.getByText(text.states.paid, { exact: true })).toBeVisible();
  await page.getByRole('combobox', { name: text.detail.technician }).click();
  await page.getByRole('option', { name: me.display_name || me.username, exact: true }).click();
  await page.getByRole('button', { name: text.detail.assign, exact: true }).click();
  await expect(page.getByText(text.states.assigned, { exact: true })).toBeVisible();

  // The entry on the iPad: MDD, two points (FAIL and PASS), one photo each, then send.
  await page.setViewportSize({ width: 1024, height: 768 });
  await page.getByRole('link', { name: text.detail.entry, exact: true }).click();
  await page.getByLabel(text.entry.mdd, { exact: true }).fill('2.150');
  await page.getByRole('button', { name: text.entry.addPoint }).click();
  const first = page.getByRole('group', { name: fill(text.entry.pointN, { n: 1 }) });
  await expect(first).toBeVisible();
  await page.getByRole('button', { name: text.entry.addPoint }).click();
  const second = page.getByRole('group', { name: fill(text.entry.pointN, { n: 2 }) });
  await expect(second).toBeVisible();
  await first.getByLabel(text.entry.wc, { exact: true }).fill('8.0');
  await first.getByLabel(text.entry.wet, { exact: true }).fill('2.200');
  await second.getByLabel(text.entry.wc, { exact: true }).fill('6.0');
  await second.getByLabel(text.entry.wet, { exact: true }).fill('2.300');
  await expect(first.getByText('FAIL', { exact: true })).toBeVisible();
  await expect(first.getByText('94.7%')).toBeVisible();
  await expect(second.getByText('PASS', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: text.entry.save, exact: true }).click();
  // Saved: the draft starts again from the server's copy.
  await expect(page.getByRole('button', { name: text.entry.save, exact: true })).toBeDisabled();
  for (const group of [first, second]) {
    await group
      .locator('input[type="file"]')
      .setInputFiles({ name: 'photo.png', mimeType: 'image/png', buffer: PNG });
    // Uploading a photo can take a while on a loaded machine.
    await expect(group.getByRole('img')).toHaveCount(1, { timeout: 30_000 });
  }
  const send = page.getByRole('button', { name: text.entry.send, exact: true });
  await expect(send).toBeEnabled();
  await send.click();
  await expect(page.getByText(text.entry.sent)).toBeVisible();

  // Checking, then the final approval by the lab executive.
  await page.goto(`/compaction/${String(id)}`);
  await expect(page.getByText(text.results.fail, { exact: true }).first()).toBeVisible();
  await page.getByRole('button', { name: text.detail.check, exact: true }).click();
  await expect(page.getByText(text.states.decided, { exact: true })).toBeVisible();
  // A trial report carries «تجريبي» instead of «مسودة»; not issued yet.
  await page.goto(`/compaction/${String(id)}/report`);
  await expect(page.getByText(text.report.draft, { exact: true })).toBeVisible();
  await expect(page.getByText('تجريبي', { exact: true })).toBeVisible();

  const final = await colleague('labfinal');
  await final.goto('/compaction/final');
  await final
    .getByRole('button', { name: `${text.final.approve}: ${number}`, exact: true })
    .click();
  await expect(final.getByText(fill(text.final.approved, { number }))).toBeVisible();

  // The issued report: no draft mark, FAIL and PASS, «غير مطابق».
  await final.goto(`/compaction/${String(id)}/report`);
  await expect(
    final.getByText('FIELD DENSITY BY NUCLEAR GAUGE METHODS REPORT', { exact: true }),
  ).toBeVisible();
  await expect(final.getByText(text.report.issued, { exact: true })).toBeVisible();
  await expect(final.getByText('مسودة', { exact: true })).toHaveCount(0);
  await expect(final.getByRole('cell', { name: 'FAIL', exact: true })).toBeVisible();
  await expect(final.getByRole('cell', { name: 'PASS', exact: true })).toBeVisible();
  await expect(final.getByText('غير مطابق', { exact: true })).toBeVisible();
});

test('a trip contract with a sample test creates its linked sample within the contract', async ({
  page,
  strings,
}) => {
  const text: Strings['compaction'] = strings.compaction;
  const customer = await makeCustomer(page);

  await page.goto('/compaction/contracts/new');
  await page.getByRole('combobox', { name: text.contracts.client }).fill(customer.name);
  await page.getByRole('option', { name: `${customer.name} (${customer.code})` }).click();
  await page.getByText(text.contracts.types.trip, { exact: true }).click();
  await page.getByLabel(text.contracts.value, { exact: true }).fill('5000');
  await page.getByLabel(text.contracts.trips, { exact: true }).fill('3');
  await page.getByRole('checkbox', { name: text.contracts.includesSample }).check();
  await page.getByRole('combobox', { name: text.contracts.sampleType }).click();
  await page.getByRole('option', { name: 'ABC', exact: true }).click();
  await page.getByRole('checkbox', { name: text.form.trial }).check();
  await page.getByRole('button', { name: text.contracts.create, exact: true }).click();
  await expect(page).toHaveURL(/\/compaction\/contracts\/\d+$/);
  const id = Number(new URL(page.url()).pathname.split('/').at(-1));
  const contract = await ok<{ sample_id: number; sample_code: string }>(
    await page.request.get(`${API}contracts/${String(id)}/`),
  );
  expect(contract.sample_code).not.toBe('');
  await expect(page.getByText(contract.sample_code, { exact: true })).toBeVisible();
  await expect(page.getByText(text.pay.contract, { exact: true })).toBeVisible();
  const sample = await ok<{ pay_status: string; code: string }>(
    await page.request.get(`/api/v1/samples/${String(contract.sample_id)}/`),
  );
  expect(sample.code).toBe(contract.sample_code);
  expect(sample.pay_status).toBe('contract');
});
