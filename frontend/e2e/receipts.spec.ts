// P8 phase end: trial level receipts «استلام المناسيب». The clean path goes through the
// screens: registered by the lab manager, assigned on the board, recorded by the technician
// on the iPad screen (readings and the 8 photos), the automatic «لا مانع», final approval by
// the lab executive, the letter as a draft until paid, then clean with its QR, and the public
// QR page. The objection path sets up the visit through the API and drives the decision and
// the re-receipt through the screens.
import { randomUUID } from 'node:crypto';

import type { APIResponse, Page } from '@playwright/test';

import { create, digits, reportToken, upload, writeHeaders } from './api';
import { expect, test, type Strings } from './fixtures';

const API = '/api/v1/receipts/';
// A valid 1×1 PNG: the site photos.
const PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==',
  'base64',
);
const SLOTS = ['g_N', 'g_S', 'g_E', 'g_W', 'm_N', 'm_S', 'm_E', 'm_W'];
const TRIAL = 'تجريبي — ليس تقريرًا رسميًا';
const TECH = 'e2e_tech';

test.use({ account: 'lab' });

/** `{{name}}` filled in, as i18next does. */
function fill(text: string, values: Record<string, string | number>): string {
  return text.replace(/\{\{(\w+)\}\}/g, (_, name: string) => String(values[name] ?? ''));
}

async function ok<T>(response: APIResponse): Promise<T> {
  expect(response.ok(), `${response.url()}: ${await response.text()}`).toBe(true);
  return (await response.json()) as T;
}

interface Receipt {
  id: number;
  letter_number: string;
  client_name: string;
  state: string;
  decision: string;
  child: number | null;
}

function client(): string {
  return `عميل تجريبي TEST ${digits(8)}`;
}

/** The id of the e2e technician, as the board lists them. */
async function technicianId(page: Page): Promise<number> {
  const list = await ok<{ id: number; name: string }[]>(
    await page.request.get(`${API}technicians/`),
  );
  const tech = list.find((item) => item.name === TECH);
  if (!tech) throw new Error('The e2e technician is not listed.');
  return tech.id;
}

test('a trial level receipt from registration to the clean letter and its QR page', async ({
  page,
  colleague,
  strings,
}) => {
  // The technician uploads 8 photos through the browser's queue.
  test.setTimeout(300_000);
  const text: Strings['receipts'] = strings.receipts;
  const name = client();

  // Registration: a typed (manual) summary by the lab manager, confirmed as typed.
  await page.goto('/receipts/new');
  await page.getByText(text.sources.manual, { exact: true }).click();
  await page.getByLabel(text.form.mg, { exact: true }).fill(`MG-9${digits(6)}`);
  await page.getByLabel(text.form.client_name, { exact: true }).fill(name);
  await page.getByLabel(text.form.plot_number, { exact: true }).fill(digits(3));
  await page.getByLabel(text.form.district, { exact: true }).fill('حي تجريبي');
  await page.getByLabel(text.form.depth, { exact: true }).fill('1.5');
  await page.getByLabel(text.form.bearing, { exact: true }).fill('2');
  await page.getByRole('checkbox', { name: text.form.is_trial }).check();
  await page.getByRole('button', { name: text.form.submit, exact: true }).click();
  await expect(page).toHaveURL(/\/receipts\/\d+$/);
  const id = Number(new URL(page.url()).pathname.split('/').at(-1));
  const registered = await ok<Receipt>(await page.request.get(`${API}${String(id)}/`));
  const letter = registered.letter_number;
  await expect(page.getByText(fill(text.form.registered, { number: letter }))).toBeVisible();
  await expect(page.getByText(text.trial, { exact: true }).first()).toBeVisible();

  // The board: today's visit, to the e2e technician.
  await page.goto('/receipts/board');
  const card = page.getByRole('listitem', { name: `${letter} — ${name}` });
  await card.getByRole('combobox', { name: `${text.board.technician}: ${letter}` }).click();
  await page.getByRole('option', { name: TECH, exact: true }).click();
  await expect(page.getByText(text.board.changed)).toBeVisible();

  // The technician's iPad: matching readings and the 8 photos, sent with keys.
  const tech = await colleague('tech');
  await tech.setViewportSize({ width: 1024, height: 768 });
  await tech.goto('/receipts/mine');
  const visit = tech.getByRole('listitem', { name: `${letter} — ${name}` });
  await visit.getByRole('link', { name: text.mine.record, exact: true }).click();
  for (const side of ['N', 'S', 'E', 'W'] as const) {
    await tech
      .getByLabel(fill(text.visitForm.reading, { side: text.directions[side] }), { exact: true })
      .fill('1.5');
  }
  await expect(
    tech.getByText(fill(text.visitForm.live, { average: '1.50', spread: '0.00' })),
  ).toBeVisible();
  await tech.getByRole('combobox', { name: text.visitForm.street }).click();
  await tech.getByRole('option', { name: text.streets.N, exact: true }).click();
  await tech.getByRole('combobox', { name: text.visitForm.bottom }).click();
  await tech.getByRole('option', { name: text.bottoms.natural, exact: true }).click();
  const inputs = tech.locator('input[type="file"]');
  await expect(inputs).toHaveCount(8);
  for (let index = 0; index < 8; index += 1) {
    await inputs
      .nth(index)
      .setInputFiles({ name: 'photo.png', mimeType: 'image/png', buffer: PNG });
  }
  await expect(tech.getByText(text.photo.complete, { exact: true })).toBeVisible({
    timeout: 30_000,
  });
  await tech.getByRole('button', { name: text.visitForm.submit, exact: true }).click();
  // Each photo is a chunked upload and an attach: the 8 take a while on the Docker backend.
  await expect(tech.getByText(fill(text.visitForm.sent, { number: letter }))).toBeVisible({
    timeout: 120_000,
  });

  // Clean: the system decided «لا مانع» by itself.
  await page.goto(`/receipts/${String(id)}`);
  await expect(page.getByText(text.decisions.auto, { exact: true })).toBeVisible();

  // The lab executive approves it.
  const final = await colleague('labfinal');
  await final.goto('/receipts/final');
  await final
    .getByRole('button', { name: `${text.final.approve}: ${letter}`, exact: true })
    .click();
  await expect(final.getByText(fill(text.final.approved, { number: letter }))).toBeVisible();

  // Not paid: the letter is still a draft, without the QR.
  await page.goto(`/receipts/${String(id)}/letter`);
  const sheet = page.getByRole('article');
  await expect(sheet).toBeVisible();
  await expect(page.getByRole('status')).toHaveText(text.letter.status.unpaid);
  await expect(sheet.getByText(letter)).toBeVisible();
  await expect(sheet.getByRole('img', { name: /باركود التحقق/ })).toHaveCount(0);

  // Paid: the clean letter with its QR code.
  await page.goto(`/receipts/${String(id)}`);
  await page.getByRole('combobox', { name: text.detail.payment }).click();
  await page.getByRole('option', { name: text.pay.paid, exact: true }).click();
  await expect(page.getByText(text.detail.paymentSaved)).toBeVisible();
  await page.goto(`/receipts/${String(id)}/letter`);
  await expect(page.getByRole('status')).toHaveText(text.letter.status.approved);
  await expect(page.getByRole('img', { name: `باركود التحقق ${letter}` })).toBeVisible();

  // The QR page: found, with the red trial notice and no staff names.
  const response = await page.goto(`/mkcl-lab/v.php?n=${reportToken(letter)}`);
  expect(response?.status()).toBe(200);
  await expect(page.getByRole('alert')).toHaveText(TRIAL);
  await expect(page.getByText(letter)).toBeVisible();
  expect(await page.content()).not.toContain('e2e_');
});

/** Registered, assigned and visited through the API: shallow, so it waits for the engineer. */
async function shallowVisit(page: Page, tech: Page): Promise<Receipt> {
  const receipt = await ok<Receipt>(
    await page.request.post(API, {
      data: {
        summary_source: 'manual',
        kind: 'level',
        mg: `MG-9${digits(6)}`,
        client_name: client(),
        plot_number: digits(3),
        district: 'حي تجريبي',
        depth: '1.5',
        bearing: '2',
        base: 'soil',
        pay_status: 'unpaid',
        is_trial: true,
      },
      headers: { ...(await writeHeaders(page)), 'Idempotency-Key': randomUUID() },
    }),
  );
  const url = `${API}${String(receipt.id)}/`;
  await create(page, `${url}assign/`, { technician: await technicianId(page) });
  for (const slot of SLOTS) {
    const file = await upload(tech, PNG, 'photo.png', 'image');
    await create(tech, `${url}photos/`, { slot, file });
  }
  const visited = await create<Receipt>(tech, `${url}visit/`, {
    readings: { N: '1.0', S: '1.0', E: '1.0', W: '1.0' },
    pit_level: null,
    street: 'N',
    bottom: 'natural',
    note: '',
  });
  expect(visited.state).toBe('visited');
  return receipt;
}

test('a shallow trial receipt: the objection with its reason, then the re-receipt', async ({
  page,
  colleague,
  strings,
}) => {
  test.slow();
  const text: Strings['receipts'] = strings.receipts;
  const tech = await colleague('tech');
  // The technician signs in once in the browser, which sets the CSRF cookie for the API.
  await tech.goto('/receipts/mine');
  const receipt = await shallowVisit(page, tech);
  const letter = receipt.letter_number;

  // The engineer's decision: an objection needs its reason.
  await page.goto(`/receipts/${String(receipt.id)}`);
  await expect(
    page.getByText(fill(text.compare.shallow, { diff: '−0.50' }), { exact: true }).first(),
  ).toBeVisible();
  await page.getByRole('button', { name: text.detail.decide, exact: true }).click();
  const dialog = page.getByRole('dialog');
  await expect(
    dialog.getByRole('radio', { name: text.decisions.objection, exact: true }),
  ).toBeChecked();
  await dialog.getByRole('button', { name: text.decision.submit, exact: true }).click();
  await expect(dialog.getByText(strings.errors.receipt_reason_required)).toBeVisible();
  await dialog
    .getByLabel(text.decision.reasonRequired, { exact: true })
    .fill('المنسوب أقل من المطلوب بنصف متر — تجريبي');
  await dialog.getByRole('button', { name: text.decision.submit, exact: true }).click();
  await expect(page.getByText(fill(text.decision.saved, { number: letter }))).toBeVisible();

  // The re-receipt: a new request linked to this one.
  await page.getByRole('button', { name: text.detail.recheck, exact: true }).click();
  await expect(page.getByRole('link', { name: text.detail.child })).toBeVisible();
  const decided = await ok<Receipt>(await page.request.get(`${API}${String(receipt.id)}/`));
  expect(decided.decision).toBe('objection');
  const child = await ok<Receipt>(await page.request.get(`${API}${String(decided.child ?? 0)}/`));
  expect(child.letter_number).not.toBe(letter);
  await expect(
    page.getByText(fill(text.detail.recheckMessage, { number: child.letter_number })),
  ).toBeVisible();
  await page.getByRole('link', { name: text.detail.child }).click();
  await expect(page.getByRole('heading', { name: child.letter_number })).toBeVisible();
  await expect(page.getByRole('link', { name: text.detail.parent })).toBeVisible();
});
