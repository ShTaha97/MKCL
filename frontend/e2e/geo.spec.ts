// P12 phase end: the GeoSystem trial tools, in the browser only (D-147 #5), as the lab manager
// who holds `lab.geo_tools.use`. The classifier, the sieve sheet with its PSD report, and the
// boring log with its TEST BORING LOG page. Nothing reaches the server.
import { expect, test } from './fixtures';

test.use({ account: 'lab' });

const PASSING = ['100', '100', '100', '100', '97', '85', '70', '55', '42', '30', '20', '12', '8'];
const SIEVES = [
  '3"',
  '2"',
  '1½"',
  '1"',
  '¾"',
  '⅜"',
  '#4',
  '#10',
  '#20',
  '#40',
  '#60',
  '#100',
  '#200',
];

/** `{{name}}` filled in, as i18next does. */
function fill(text: string, values: Record<string, string | number>): string {
  return text.replace(/\{\{(\w+)\}\}/g, (_, name: string) => String(values[name] ?? ''));
}

test('the three GeoSystem tools work from the menu and print', async ({ page, strings }) => {
  // Three tools and two print pages in one journey.
  test.slow();
  const nav = strings.nav;
  const geo = strings.geo;

  await page.goto('/');
  const group = page.getByRole('group', { name: nav.geoGroup });

  // USCS: example A is a sandy lean clay.
  await group.getByRole('link', { name: nav.geoUscs }).click();
  await expect(page).toHaveURL(/\/lab\/geo\/uscs$/);
  const verdict = page.getByRole('region', { name: geo.uscs.result }).getByRole('status');
  await expect(verdict).toContainText(geo.uscs.errors.needP200);
  await page.getByLabel(geo.uscs.p4).fill('95');
  await page.getByLabel(geo.uscs.p200).fill('65');
  await page.getByLabel(geo.uscs.LL).fill('45');
  await page.getByLabel(geo.uscs.PL).fill('20');
  await expect(verdict).toContainText('CL');
  await expect(verdict).toContainText(fill(geo.uscs.pi, { value: 25 }));

  // Sieve: the made-up sample is SP-SC with Cu 25.16 and Cc 0.64.
  await group.getByRole('link', { name: nav.geoSieve }).click();
  await expect(page).toHaveURL(/\/lab\/geo\/sieve$/);
  for (const [index, sieve] of SIEVES.entries()) {
    await page
      .getByLabel(fill(geo.sieve.passFor, { sieve }), { exact: true })
      .fill(PASSING[index] ?? '');
  }
  await page.getByLabel(geo.sieve.fields.ll).fill('30');
  await page.getByLabel(geo.sieve.fields.pl).fill('22');
  await expect(page.getByRole('cell', { name: '25.16' })).toBeVisible();
  await expect(page.getByRole('cell', { name: '0.64' })).toBeVisible();
  await expect(page.getByText('SP-SC', { exact: true })).toBeVisible();
  await expect(page.getByRole('img', { name: geo.sieve.chart })).toBeVisible();
  await page.getByRole('link', { name: geo.sieve.report }).click();
  await expect(page).toHaveURL(/\/lab\/geo\/sieve\/print$/);
  await expect(
    page.getByRole('heading', { name: 'PARTICLE SIZE DISTRIBUTION REPORT' }),
  ).toBeVisible();
  await expect(page.getByRole('img', { name: 'Grain size distribution' })).toBeVisible();
  // The print page reads the sample back from this browser's storage.
  await expect(
    page.getByRole('cell', { name: 'SP-SC — Poorly graded sand with clay and gravel' }),
  ).toBeVisible();

  // Boring log: a GC layer at 0 m shows on the TEST BORING LOG page.
  await group.getByRole('link', { name: nav.geoLog }).click();
  await expect(page).toHaveURL(/\/lab\/geo\/log$/);
  const cell = (n: number, field: keyof typeof geo.log.cols) =>
    page.getByLabel(fill(geo.log.cell, { n, field: geo.log.cols[field] }), { exact: true });
  await cell(1, 'depth').fill('0');
  await cell(1, 'uscs').selectOption('GC');
  await cell(1, 'desc').fill('Clayey gravel (trial)');
  await cell(1, 'nval').fill('25');
  await page.getByRole('link', { name: geo.log.preview }).click();
  await expect(page).toHaveURL(/\/lab\/geo\/log\/print$/);
  const sheet = page.getByRole('region', { name: 'TEST BORING LOG B-1' });
  await expect(sheet.getByText('TEST BORING LOG', { exact: true })).toBeVisible();
  await expect(sheet.getByText('Clayey gravel (trial)')).toBeVisible();
  await expect(sheet.getByText('PAGE 1 of 1')).toBeVisible();
});
