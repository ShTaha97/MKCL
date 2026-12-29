// P9 phase end: a trial lab sample «عينة» through the screens. The lab manager (who holds
// both samples rights) creates a soil sample, receives it with one photo, assigns a test,
// uploads a result file for every test, and issues it.
import { makeCustomer, tinyPdf } from './api';
import { expect, test, type Strings } from './fixtures';

// A valid 1×1 PNG: the receipt photo.
const PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==',
  'base64',
);

// Uploads go through the chunked upload: allow a busy machine time.
const SLOW = 60_000;

test.use({ account: 'lab' });

test('a trial soil sample from the form to «صدر»', async ({ page, strings }) => {
  test.setTimeout(240_000);
  const text: Strings['samples'] = strings.samples;
  await page.goto('/samples');
  const customer = await makeCustomer(page);

  // The type picker, then the form with the default tests ticked.
  await page.getByRole('link', { name: text.list.new }).click();
  await page.locator('a[href="/samples/new?type=soil"]').click();
  const tests = page.getByRole('group', { name: text.new.tests });
  await expect(tests.getByRole('checkbox', { name: /Sieve Analysis/ })).toBeChecked({
    timeout: SLOW,
  });
  await expect(tests.getByRole('checkbox', { name: /Atterberg/ })).toBeChecked();
  await expect(tests.getByRole('checkbox', { name: /Modified Proctor/ })).toBeChecked();
  const picker = page.getByRole('combobox', { name: text.new.customer, exact: true });
  await picker.click();
  await picker.fill(customer.name);
  await page.getByRole('option', { name: customer.name }).click();
  await page.getByLabel(text.new.project_text, { exact: true }).fill('قطعة تجريبية TEST');
  await page.getByRole('checkbox', { name: text.new.trial }).check();
  await page.getByRole('button', { name: text.new.save }).click();
  await expect(page).toHaveURL(/\/samples\/\d+$/, { timeout: SLOW });
  await expect(page.getByTestId('sample-code')).toHaveText(/^TEST-\d+$/);
  await expect(page.getByText(text.states.new).first()).toBeVisible({ timeout: SLOW });

  // Receipt: the client brought it, one photo.
  await page.locator('section[aria-labelledby="sample-receive"] input[type="file"]').setInputFiles({
    name: 'receipt.png',
    mimeType: 'image/png',
    buffer: PNG,
  });
  await page.getByRole('button', { name: text.receive.confirm }).click();
  await expect(page.getByText(text.states.in_lab).first()).toBeVisible({ timeout: SLOW });

  // Assign the sieve test to the first person offered.
  const sieve = page.getByRole('row').filter({ hasText: 'Sieve Analysis' });
  await sieve.getByPlaceholder(text.tests.assign).click();
  await page.getByRole('option').first().click();
  await expect(page.getByText(text.states.testing).first()).toBeVisible({ timeout: SLOW });

  // A result file for each of the three tests.
  for (const name of ['Sieve Analysis', 'Atterberg Limits', 'Modified Proctor']) {
    const row = page.getByRole('row').filter({ hasText: name });
    await row
      .locator('input[type="file"]')
      .setInputFiles({ name: 'result.pdf', mimeType: 'application/pdf', buffer: tinyPdf() });
    await expect(row.getByRole('link', { name: 'result.pdf' })).toBeVisible({ timeout: SLOW });
  }
  await expect(page.getByText(text.states.checking).first()).toBeVisible({ timeout: SLOW });

  await page.getByRole('button', { name: text.issue.confirm, exact: true }).click();
  await expect(page.getByText(text.states.issued, { exact: true }).first()).toBeVisible({
    timeout: SLOW,
  });
});
