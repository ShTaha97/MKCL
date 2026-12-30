// P11 phase end: a trial concrete pour «الخرسانة» to its 7-day final approval. The request,
// the distribution and the receiver are set up through the API; the screens do the key
// steps: the iPad execution (a batch with 2 cylinders and a site photo), delivery, coding
// with its checks, the tank, opening the 7-day group early and extracting it, the crush entry
// with its live result (150/300/12500 g/600 kN → 34.0 MPa, 2360 kg/m³), sending and
// reviewing the report, and the lab executive's final approval with its CN-S- number. The
// pour stays in the tank: its 28-day report is still open.
import type { APIResponse, Page } from '@playwright/test';

import { create, makeCustomer } from './api';
import { expect, test, type Strings } from './fixtures';

const API = '/api/v1/concrete/pours/';
// A valid 1×1 PNG: the stage photos.
const PNG = {
  name: 'photo.png',
  mimeType: 'image/png',
  buffer: Buffer.from(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==',
    'base64',
  ),
};

test.use({ account: 'lab' });

// Photo uploads and steps on the busy Docker backend take a while.
const SLOW = { timeout: 60_000 };

/** `{{name}}` filled in, as i18next does. */
function fill(text: string, values: Record<string, string | number>): string {
  return text.replace(/\{\{(\w+)\}\}/g, (_, name: string) => String(values[name] ?? ''));
}

async function ok<T>(response: APIResponse): Promise<T> {
  expect(response.ok(), `${response.url()}: ${await response.text()}`).toBe(true);
  return (await response.json()) as T;
}

interface Pour {
  id: number;
  ref: string;
  code: string;
  state: string;
}

async function myId(page: Page): Promise<number> {
  return (await ok<{ id: number }>(await page.request.get('/api/v1/auth/me/'))).id;
}

test('a trial pour from execution to the 7-day final approval', async ({
  page,
  colleague,
  strings,
}) => {
  test.setTimeout(300_000);
  const text: Strings['concrete'] = strings.concrete;
  const customer = await makeCustomer(page);
  const me = await myId(page);
  const pour = await create<Pour>(page, API, {
    customer: customer.id,
    project_text: 'مشروع تجريبي TEST',
    pour_location: 'سقف تجريبي',
    strength: 'C-35',
    is_trial: true,
  });
  expect(pour.ref).toMatch(/^TEST-\d+$/);
  await create(page, `${API}${String(pour.id)}/distribute/`, {
    technician: me,
    planned_count: 2,
  });

  // The pour technician's iPad: one batch with 2 cylinders and a site photo.
  await page.setViewportSize({ width: 1024, height: 768 });
  await page.goto(`/concrete/${String(pour.id)}`);
  await page.getByRole('link', { name: text.steps.executeOpen }).click(SLOW);
  await page.getByLabel(text.loads.mixer, { exact: true }).fill('M-1');
  await page.getByLabel(text.loads.slump, { exact: true }).fill('100');
  await page.getByLabel(text.loads.cylinders, { exact: true }).fill('2');
  await page.getByLabel(text.photos.site, { exact: true }).setInputFiles(PNG, SLOW);
  await page.getByRole('button', { name: text.steps.executeSubmit }).click(SLOW);
  await expect(page.getByTestId('pour-state')).toHaveText(text.states.executed, SLOW);

  await create(page, `${API}${String(pour.id)}/assign-receiver/`, { receiver: me });
  await page.reload();
  await expect(page.getByTestId('pour-state')).toHaveText(text.states.assigned, SLOW);

  // Delivery to the lab, then coding with both checks.
  await page.getByLabel(text.photos.receive, { exact: true }).setInputFiles(PNG, SLOW);
  await page.getByRole('button', { name: text.steps.deliverSubmit }).click(SLOW);
  await expect(page.getByTestId('pour-state')).toHaveText(text.states.delivered, SLOW);
  const coding = page.getByRole('region', { name: text.steps.code });
  await coding.getByRole('checkbox', { name: text.steps.labelsMatch }).check(SLOW);
  await coding.getByRole('checkbox', { name: text.steps.intact }).check(SLOW);
  await coding.getByLabel(text.photos.code, { exact: true }).setInputFiles(PNG, SLOW);
  await coding.getByRole('button', { name: text.steps.codeSubmit }).click(SLOW);
  await expect(page.getByTestId('pour-state')).toHaveText(text.states.coded, SLOW);
  const coded = await ok<Pour & { specimens: { sid: string; age: number }[] }>(
    await page.request.get(`${API}${String(pour.id)}/`),
  );
  expect(coded.specimens.map((s) => [s.sid, s.age])).toEqual([
    ['S1', 7],
    ['S2', 28],
  ]);

  // The tank, then the 7-day group opened early and taken out.
  await page.getByLabel(text.photos.tank, { exact: true }).setInputFiles(PNG, SLOW);
  await page.getByRole('button', { name: text.steps.tankSubmit }).click(SLOW);
  await expect(page.getByTestId('pour-state')).toHaveText(text.states.tank, SLOW);
  const seven = page.getByRole('listitem', { name: fill(text.ages.title, { age: 7 }) });
  await seven.getByRole('button', { name: text.ages.openEarly }).click(SLOW);
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('textbox').fill('طلب العميل');
  await dialog.getByRole('button', { name: text.ages.openEarly }).click(SLOW);
  await seven.getByLabel(text.photos.extract, { exact: true }).setInputFiles(PNG, SLOW);
  await seven.getByRole('button', { name: text.ages.extract, exact: true }).click(SLOW);
  await seven.getByRole('link', { name: text.ages.crush }).click(SLOW);

  // Crushing S1: the live result, the fracture type and the 3 photos.
  await page.getByLabel(text.crush.weight, { exact: true }).fill('12500');
  await page.getByLabel(text.crush.diameter, { exact: true }).fill('150');
  await page.getByLabel(text.crush.length, { exact: true }).fill('300');
  await page.getByLabel(text.crush.load, { exact: true }).fill('600');
  await expect(page.getByTestId('calc-S1')).toContainText('34.0 MPa');
  await expect(page.getByTestId('calc-S1')).toContainText('2360');
  await page.getByRole('combobox', { name: text.crush.fracture }).click(SLOW);
  await page
    .getByRole('option', { name: fill(text.crush.type, { n: 3 }), exact: true })
    .click(SLOW);
  for (const slot of ['machine', 'weight', 'size'] as const) {
    await page.getByLabel(text.photoStages[slot], { exact: true }).setInputFiles(PNG, SLOW);
  }
  await page.getByRole('button', { name: text.crush.save }).click(SLOW);
  await expect(page.getByText(text.crush.saved)).toBeVisible(SLOW);

  // The report: sent, then the review approved.
  await page.getByRole('link', { name: text.ages.report }).click(SLOW);
  await expect(page.getByTestId('avg-mpa')).toHaveText('34.0');
  await page.getByRole('button', { name: fill(text.report.send, { age: 7 }) }).click(SLOW);
  await page.getByRole('button', { name: text.report.review }).click(SLOW);
  await expect(page.getByText(text.reportStates.final, { exact: true })).toBeVisible(SLOW);

  // The lab executive gives the final approval: the report number.
  const final = await colleague('labfinal');
  await final.goto(`/concrete/${String(pour.id)}/ages/7/report`);
  await final.getByRole('button', { name: text.report.final }).click(SLOW);
  await expect(final.getByTestId('report-number')).toHaveText(/^CN-S-\d{5}$/, SLOW);
  await expect(final.getByText(text.reportStates.done, { exact: true })).toBeVisible();

  // The 28-day report is still open, so the pour stays in the tank.
  const after = await ok<Pour>(await page.request.get(`${API}${String(pour.id)}/`));
  expect(after.state).toBe('tank');
  await page.goto(`/concrete/${String(pour.id)}`);
  await expect(page.getByTestId('pour-state')).toHaveText(text.states.tank, SLOW);
});
