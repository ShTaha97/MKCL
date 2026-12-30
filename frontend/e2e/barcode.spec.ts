// P3-T08: barcode & reports end to end, with the three people of the approval chain:
// the engineer (responsible), the barcode manager (approver) and the final approver.
// The account of `page` is named in each test; the others are `colleague`s.
import type { Page } from '@playwright/test';

import {
  digits,
  makeCustomer,
  makeProject,
  makeReport,
  makeType,
  post,
  tinyPdf,
  uploadPdf,
} from './api';
import { expect, test, type Strings } from './fixtures';
import { pick } from './pick';

const reportUrl = (id: number) => `/barcode/reports/${String(id)}`;
const status = (page: Page, value: number) => page.locator(`[data-status="${String(value)}"]`);

/** An action button, then the same button in its confirmation. */
async function act(page: Page, strings: Strings, name: 'send' | 'final') {
  await page.getByRole('button', { name: strings.barcode.actions[name], exact: true }).click();
  await page
    .getByRole('dialog')
    .getByRole('button', { name: strings.barcode.actions[name], exact: true })
    .click();
  await expect(page.getByText(strings.barcode.actions.done[name])).toBeVisible();
}

/** `button` is "upload" for the first file, "replace" once the report has one. */
async function chooseFile(page: Page, strings: Strings, button: 'upload' | 'replace') {
  const chooser = page.waitForEvent('filechooser');
  await page.getByRole('button', { name: strings.barcode.actions[button], exact: true }).click();
  await (
    await chooser
  ).setFiles({ name: 'test-report.pdf', mimeType: 'application/pdf', buffer: tinyPdf() });
}

test.describe('the final approver', () => {
  test.use({ account: 'final' });

  test('adds a report type', async ({ page, strings }) => {
    const code = `TST${digits(8)}`;
    const name = `نوع تجريبي ${code}`;
    const text = strings.barcode.types;

    await page.goto('/barcode/types');
    await page.getByRole('button', { name: text.add, exact: true }).click();
    const dialog = page.getByRole('dialog');
    await dialog.getByLabel(text.name, { exact: true }).fill(name);
    await dialog.getByLabel(text.code, { exact: true }).fill(code);
    await dialog.getByRole('button', { name: text.create }).click();

    await expect(dialog).toBeHidden();
    await expect(page.getByRole('row', { name: new RegExp(code) })).toBeVisible();
  });
});

test('the manager adds a report and assigns the engineer', async ({ page, colleague, strings }) => {
  const type = await makeType(await colleague('final'));
  await page.goto('/barcode/reports/new');
  const customer = await makeCustomer(page);
  const project = await makeProject(page, customer);
  const number = `${type.code}-1`;
  const text = strings.barcode.add;
  const form = page.getByRole('main');

  await pick(page, form, text.type, `${type.name} (${type.code})`, { search: type.code });
  await form.getByLabel(text.number, { exact: true }).fill(number);
  await pick(page, form, text.project, project.name);
  await pick(page, form, text.responsible, 'e2e_engineer');
  await pick(page, form, text.approver, 'e2e_barcode');
  await form.getByRole('button', { name: text.submit }).click();

  await expect(page.getByRole('heading', { name: number })).toBeVisible();
  await expect(status(page, 1)).toBeVisible();
  await expect(form).toContainText('e2e_engineer');
  await expect(form).toContainText(project.name);
});

test.describe('the engineer’s own report', () => {
  test.use({ account: 'engineer' });

  test('upload, send, final approval: the report is finished and stamped', async ({
    page,
    colleague,
    strings,
  }) => {
    const manager = await colleague('barcode');
    await manager.goto('/barcode/reports');
    const final = await colleague('final');
    await final.goto('/barcode/reports');
    const report = await makeReport(manager, final);

    await page.goto(reportUrl(report.id));
    await chooseFile(page, strings, 'upload');
    // Three requests: parts, assembly and attaching to the report.
    await expect(status(page, 3)).toBeVisible({ timeout: 30_000 });

    await manager.goto(reportUrl(report.id));
    await act(manager, strings, 'send');
    await expect(status(manager, 7)).toBeVisible();

    await final.goto(reportUrl(report.id));
    await act(final, strings, 'final');
    await expect(status(final, 5)).toBeVisible();

    await page.reload();
    await expect(status(page, 5)).toBeVisible();
    const link = page.getByRole('link', { name: strings.barcode.report.downloadStamped });
    const stamped = await page.request.get((await link.getAttribute('href')) ?? '');
    expect(stamped.status()).toBe(200);
    const body = await stamped.body();
    expect(body.subarray(0, 5).toString()).toBe('%PDF-');
    // The QR code and caption were added to the one-page original.
    expect(body.length).toBeGreaterThan(tinyPdf().length);
    // Nothing is left to do on a finished report.
    await expect(
      page.getByRole('button', { name: strings.barcode.actions.upload, exact: true }),
    ).toHaveCount(0);
  });

  test('rejected with a reason, then uploaded again', async ({ page, colleague, strings }) => {
    const manager = await colleague('barcode');
    await manager.goto('/barcode/reports');
    const report = await makeReport(manager, await colleague('final'));
    await page.goto(reportUrl(report.id));
    await uploadPdf(page, report);

    const reason = `سبب تجريبي TEST ${digits(6)}`;
    const actions = strings.barcode.actions;
    await manager.goto(reportUrl(report.id));
    await manager.getByRole('button', { name: actions.reject, exact: true }).click();
    const dialog = manager.getByRole('dialog');
    const confirm = dialog.getByRole('button', { name: actions.reject, exact: true });
    await confirm.click();
    await expect(dialog.getByText(strings.errors.reason_required)).toBeVisible();
    await dialog.getByLabel(actions.reason).fill(reason);
    await confirm.click();
    await expect(status(manager, 4)).toBeVisible();

    await page.reload();
    await expect(status(page, 4)).toBeVisible();
    await expect(page.getByText(reason)).toBeVisible();
    await chooseFile(page, strings, 'replace');
    await expect(status(page, 3)).toBeVisible({ timeout: 30_000 });
  });
});

test.describe('engineer restrictions', () => {
  test.use({
    account: 'engineer',
    // Chromium itself logs the refused requests.
    allowedConsoleErrors: [/status of 404/],
  });

  test('no approval, rejection, deletion or type management', async ({
    page,
    colleague,
    strings,
  }) => {
    const manager = await colleague('barcode');
    await manager.goto('/barcode/reports');
    const final = await colleague('final');
    await final.goto('/barcode/reports');
    const report = await makeReport(manager, final);
    await page.goto(reportUrl(report.id));
    await uploadPdf(page, report);
    const actions = strings.barcode.actions;

    const expectNoActions = async () => {
      for (const name of [actions.send, actions.final, actions.reject, actions.delete]) {
        await expect(page.getByRole('button', { name, exact: true })).toHaveCount(0);
      }
      await expect(page.getByRole('heading', { name: strings.barcode.versions.title })).toHaveCount(
        0,
      );
    };

    // Uploaded, then awaiting final approval: the engineer may act on neither.
    await page.reload();
    await expect(status(page, 3)).toBeVisible();
    await expect(page.getByRole('heading', { name: strings.barcode.history.title })).toBeVisible();
    await expectNoActions();

    const url = `/api/v1/barcode/reports/${String(report.id)}`;
    const refuses = async (path: string, code: string, data?: unknown) => {
      const response = await post(page, `${url}/${path}/`, data);
      expect(response.status(), path).toBe(403);
      expect(((await response.json()) as { code: string }).code).toBe(code);
    };
    await refuses('send', 'send_denied');
    await refuses('reject', 'reject_denied', { reason: 'TEST' });
    await refuses('final-approve', 'final_denied');
    await refuses('restamp', 'restamp_denied');

    expect((await post(manager, `${url}/send/`)).status()).toBe(200);
    await page.reload();
    await expect(status(page, 7)).toBeVisible();
    await expectNoActions();
    await refuses('final-approve', 'final_denied');

    await page.goto('/barcode/types');
    await expect(
      page.getByRole('button', { name: strings.barcode.types.add, exact: true }),
    ).toHaveCount(0);
    const type = await post(page, '/api/v1/barcode/types/', { name: 'TEST', code: 'TEST' });
    expect(type.status()).toBe(403);
  });

  test('someone else’s report does not exist for them', async ({ page, colleague, strings }) => {
    const manager = await colleague('barcode');
    await manager.goto('/barcode/reports');
    const type = await makeType(await colleague('final'));
    const project = await makeProject(manager, await makeCustomer(manager));
    const number = `${type.code}-1`;
    const made = await post(manager, '/api/v1/barcode/reports/', {
      number,
      type: type.id,
      project: project.id,
    });
    expect(made.status()).toBe(201);
    const { id } = (await made.json()) as { id: number };

    await page.goto('/barcode/reports');
    await page.getByRole('searchbox', { name: strings.master.search }).fill(number);
    await expect(page.getByText(strings.master.noResults)).toBeVisible();
    await page.goto(reportUrl(id));
    await expect(page.getByRole('alert')).toContainText(strings.errors.not_found);
    expect((await page.request.get(`/api/v1/barcode/reports/${String(id)}/`)).status()).toBe(404);
  });
});
