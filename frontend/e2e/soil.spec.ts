// P7 phase end: one trial soil project from registration to the issued report, then its
// QR page. Registration, dispatch and the driller's log (Phase 6, with their own screens
// and unit tests) go through the real API as the lab manager; the office work of Phase 7
// goes through the screens: description, log approval, a settlement footing, the writer,
// the review, and final approval by the lab executive.
import { randomInt } from 'node:crypto';

import type { APIResponse, Page } from '@playwright/test';

import { create, digits, fakeMobile, reportToken, tinyPdf, upload, writeHeaders } from './api';
import { expect, test, type Strings } from './fixtures';

const SOIL = '/api/v1/soil/';
// A valid 1×1 PNG: the site and borehole photos.
const PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==',
  'base64',
);
const MESSAGE = 'التأسيس 1.5 التحمل 2 Es 10000 H 5';
const TRIAL = 'تجريبي — ليس تقريرًا رسميًا';

test.use({ account: 'lab' });

/** `{{name}}` filled in, as i18next does. */
function fill(text: string, values: Record<string, string | number>): string {
  return text.replace(/\{\{(\w+)\}\}/g, (_, name: string) => String(values[name] ?? ''));
}

async function ok<T>(response: APIResponse): Promise<T> {
  expect(response.ok(), `${response.url()}: ${await response.text()}`).toBe(true);
  return (await response.json()) as T;
}

async function send(page: Page, method: 'patch' | 'put', url: string, data: unknown) {
  return ok(await page.request[method](url, { data, headers: await writeHeaders(page) }));
}

/** A day far ahead that no other run uses, so its board holds only this project. */
function freeDay(): string {
  const day = new Date(Date.UTC(2040, 0, 1) + randomInt(20_000) * 86_400_000);
  return day.toISOString().slice(0, 10);
}

interface Board {
  lanes: { id: number; is_off: boolean; stops: { id: number; soil_project: number | null }[] }[];
}

/** Phase 6 through the API: registered with a new customer, on an approved board, and the driller's log sent. */
async function drilled(page: Page): Promise<{ id: number; mg: string }> {
  const project = await create<{ id: number; mg: string }>(page, `${SOIL}projects/`, {
    is_trial: true,
    // The lab manager adds the customer while registering (D-140).
    new_customer: {
      kind: 'individual',
      name: `عميل تجريبي TEST ${digits(8)}`,
      mobile: fakeMobile(),
    },
    district: 'حي تجريبي',
    plan: `مخطط تجريبي ${digits(8)}`,
    plot_number: digits(4),
    // Deferred payment: on the board, but final approval needs a written reason.
    pay_status: 'deferred',
    price: '1600.00',
    location: '24.467200, 39.611100',
  });
  const base = `${SOIL}projects/${String(project.id)}/`;
  await create(page, `${base}plot/approve/`);

  // Registration put it on tomorrow's board; it moves to a board of its own and is approved.
  const tomorrow = await ok<{ day: string } & Board>(
    await page.request.get(`${SOIL}dispatch/${tomorrowIso()}/`),
  );
  const stop = tomorrow.lanes
    .flatMap((lane) => lane.stops)
    .find((item) => item.soil_project === project.id);
  if (!stop) throw new Error('The new project is not on the board.');
  const day = freeDay();
  const board = await ok<Board>(await page.request.get(`${SOIL}dispatch/${day}/`));
  const lane = board.lanes.find((item) => !item.is_off);
  if (!lane) throw new Error('No rig works that day.');
  await create(page, `${SOIL}dispatch/stops/${String(stop.id)}/move/`, { lane: lane.id });
  await create(page, `${SOIL}dispatch/${day}/approve/`);

  // The driller: arrived, the borehole, the photos, the ground level, then send.
  const log = await create<{ id: number }>(page, `${SOIL}field/stops/${String(stop.id)}/arrived/`);
  const logUrl = `${SOIL}field/logs/${String(log.id)}/`;
  await send(page, 'put', `${logUrl}boreholes/`, {
    boreholes: [
      {
        name: 'B1',
        lat: '24.4672000',
        lng: '39.6111000',
        water_depth: 'لا يوجد',
        layers: [
          {
            depth_from: '0',
            depth_to: '3',
            soil_type: 'رمل — Sand',
            colour: 'بني',
            moisture: 'جاف',
          },
        ],
        spt: [{ depth_from: '1.5', depth_to: '1.95', n1: 5, n2: 7, n3: 9 }],
      },
    ],
  });
  await send(page, 'patch', logUrl, { ground_level: 'مستوي' });
  for (const [slot, borehole] of [
    ['N', ''],
    ['S', ''],
    ['E', ''],
    ['W', ''],
    ['B', 'B1'],
    ['B', 'B1'],
  ]) {
    const file = await upload(page, PNG, 'photo.png', 'image');
    await create(page, `${logUrl}photos/`, { slot, borehole, file });
  }
  await create(page, `${logUrl}submit/`);
  return project;
}

function tomorrowIso(): string {
  // The board's "tomorrow" is the lab's (Riyadh, UTC+3), as the server counts it.
  const riyadh = new Date(Date.now() + 3 * 3_600_000);
  return new Date(riyadh.getTime() + 86_400_000).toISOString().slice(0, 10);
}

/** Every box of a checklist (fieldset). */
async function tickAll(page: Page, legend: string) {
  const boxes = page.getByRole('dialog').getByRole('group', { name: legend }).getByRole('checkbox');
  for (const box of await boxes.all()) await box.check();
}

async function dialogAction(page: Page, name: string) {
  await page.getByRole('dialog').getByRole('button', { name, exact: true }).click();
}

test('a trial soil project from registration to the issued report and its QR page', async ({
  page,
  colleague,
  strings,
}) => {
  test.slow();
  const text: Strings['soil'] = strings.soil;
  const project = await drilled(page);
  await page.goto(`/soil/projects/${String(project.id)}`);

  // Description: the SPT suggestion, saved; then the log approval with the pasted message.
  const layer = fill(text.describe.layerName, { hole: 'B1', number: 1 });
  await page
    .getByRole('button', { name: fill(text.describe.useFor, { name: layer }), exact: true })
    .click();
  await page.getByRole('button', { name: text.describe.save, exact: true }).click();
  await expect(page.getByText(text.describe.saved)).toBeVisible();
  await page.getByRole('button', { name: text.describe.approve, exact: true }).click();
  const approval = page.getByRole('dialog');
  await approval.getByLabel(text.approve.message, { exact: true }).fill(MESSAGE);
  await approval.getByRole('button', { name: text.approve.read, exact: true }).click();
  await expect(approval.getByLabel(text.approve.depth, { exact: true })).toHaveValue('1.5');
  await approval.getByLabel(text.approve.fill_cm, { exact: true }).fill('30');
  await approval.getByLabel(text.approve.gravel_cm, { exact: true }).fill('10');
  await tickAll(page, text.approve.checks);
  await dialogAction(page, text.approve.submit);
  await expect(page.getByText(text.approve.done)).toBeVisible();

  // The settlement: one footing, then the calculation is ready.
  await expect(page.getByText(text.calc.notReady)).toBeVisible();
  await page.getByRole('button', { name: text.calc.addFooting, exact: true }).click();
  await page.getByRole('dialog').getByLabel(text.calc.width, { exact: true }).fill('2');
  await page.getByRole('dialog').getByLabel(text.calc.length, { exact: true }).fill('2');
  await dialogAction(page, text.calc.addSubmit);
  await expect(page.getByText(text.calc.ready)).toBeVisible();

  // The writer: this lab manager, who uploads the PDF with the 9 checks.
  await page.getByRole('button', { name: text.report.assign, exact: true }).click();
  await page.getByRole('dialog').getByRole('combobox', { name: text.report.writer }).click();
  await page.getByRole('option', { name: 'e2e_lab' }).click();
  await dialogAction(page, text.report.assignSubmit);
  await expect(page.getByText(text.report.assigned)).toBeVisible();

  await page.getByRole('button', { name: text.report.upload, exact: true }).click();
  await page
    .getByRole('dialog')
    .locator('input[type="file"]')
    .setInputFiles({ name: 'test-report.pdf', mimeType: 'application/pdf', buffer: tinyPdf() });
  await tickAll(page, text.report.writerChecks);
  await dialogAction(page, text.report.uploadSubmit);
  await expect(page.getByText(text.report.uploaded)).toBeVisible();

  // The review: the 10 checks, then on to final approval.
  await page.getByRole('button', { name: text.report.review, exact: true }).click();
  await tickAll(page, text.report.reviewChecks);
  await dialogAction(page, text.report.reviewSubmit);
  await expect(page.getByText(text.report.reviewed)).toBeVisible();

  // The lab executive issues it: not paid, so with a written reason.
  const final = await colleague('labfinal');
  await final.goto('/soil/final');
  const card = final.getByRole('article', { name: project.mg });
  await card.getByRole('button', { name: text.final.approveButton, exact: true }).click();
  const dialog = final.getByRole('dialog');
  await dialogAction(final, text.final.approveSubmit);
  await expect(dialog.getByText(strings.errors.required)).toBeVisible();
  await dialog
    .getByLabel(text.final.unpaidReason, { exact: true })
    .fill('سداد آجل متفق عليه — تجريبي');
  await dialogAction(final, text.final.approveSubmit);
  // Stamping the PDF with its QR code takes the longest of any step on the Docker backend.
  await expect(final.getByText(fill(text.final.done.approve, { mg: project.mg }))).toBeVisible({
    timeout: 30_000,
  });

  // The QR page: found, with the red trial notice and no staff names.
  const response = await page.goto(`/mkcl-lab/v.php?n=${reportToken(project.mg)}`);
  expect(response?.status()).toBe(200);
  await expect(page.getByRole('alert')).toHaveText(TRIAL);
  await expect(page.getByText(project.mg)).toBeVisible();
  expect(await page.content()).not.toContain('e2e_');
});
