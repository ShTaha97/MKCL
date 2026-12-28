// P2-T04: master data end to end. Runs in both projects (ar-rtl, en-ltr). Every record is
// new and clearly fake: names say «تجريبي TEST», ID numbers start with 9, mobiles with 00.
import { digits, fakeIdNumber, fakeMobile, makeCustomer, makeProject, post } from './api';
import { expect, test } from './fixtures';
import { pick } from './pick';

test.use({ account: 'admin' });

// The admin holds both sections, so one is chosen first; deep links work after that.
test.beforeEach(async ({ page, strings }) => {
  await page.goto('/');
  await page.getByRole('button', { name: strings.sections.barcode.name }).click();
  await expect(page.getByRole('navigation', { name: strings.nav.label })).toBeVisible();
});

test.describe('the server refuses a second customer with the same ID', () => {
  // Chromium itself logs the refused request.
  test.use({ allowedConsoleErrors: [/status of (400|409)/] });

  test('add a customer, then be warned about a duplicate', async ({ page, strings }) => {
    const name = `عميل تجريبي TEST ${digits(8)}`;
    const id = fakeIdNumber();
    const mobile = fakeMobile();
    const text = strings.master.customers;
    const dialog = page.getByRole('dialog');

    await page.goto('/master/customers');
    await page.getByRole('button', { name: text.add, exact: true }).click();
    await dialog.getByLabel(text.name, { exact: true }).fill(name);
    await dialog.getByLabel(text.idNumber, { exact: true }).fill(id);
    await dialog.getByLabel(text.mobile, { exact: true }).fill(mobile);
    await dialog.getByRole('button', { name: text.create }).click();
    await expect(page.getByRole('heading', { name })).toBeVisible();
    // Only the masked number is shown.
    await expect(page.getByRole('main')).not.toContainText(id);

    await page.goto('/master/customers');
    await page.getByRole('button', { name: text.add, exact: true }).click();
    await dialog.getByLabel(text.name, { exact: true }).fill(name);
    await expect(dialog.getByText(text.duplicatesTitle)).toBeVisible();
    await expect(dialog.getByRole('link', { name })).toBeVisible();
    await dialog.getByLabel(text.idNumber, { exact: true }).fill(id);
    await dialog.getByRole('button', { name: text.create }).click();
    await expect(dialog.getByText(strings.errors.duplicate)).toBeVisible();
    await expect(dialog).toBeVisible();
  });
});

test('find a customer by the whole ID number', async ({ page, strings }) => {
  await page.goto('/master/customers');
  const id = fakeIdNumber();
  const customer = await makeCustomer(page, { id_number: id });
  const text = strings.master.customers;

  await page.getByRole('button', { name: text.findById }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel(text.idNumber, { exact: true }).fill(id);
  await dialog.getByRole('button', { name: text.findSubmit, exact: true }).click();
  await dialog.getByRole('link', { name: customer.name }).click();

  await expect(page.getByRole('heading', { name: customer.name })).toBeVisible();
  await expect(page.getByRole('main')).not.toContainText(id);
  await page.getByRole('button', { name: text.showId }).click();
  await expect(page.getByRole('main')).toContainText(id);
});

test('add an engineering office and a plot, then approve the plot', async ({ page, strings }) => {
  const office = `مكتب تجريبي TEST ${digits(8)}`;
  const plan = digits(7);
  const dialog = page.getByRole('dialog');
  const offices = strings.master.offices;
  const plots = strings.master.plots;

  await page.goto('/master/offices');
  await page.getByRole('button', { name: offices.add, exact: true }).click();
  await dialog.getByLabel(offices.name, { exact: true }).fill(office);
  await dialog.getByRole('button', { name: offices.create }).click();
  await expect(page.getByRole('heading', { name: office })).toBeVisible();

  await page.goto('/master/plots');
  await page.getByRole('button', { name: plots.add, exact: true }).click();
  await dialog.getByLabel(plots.plan, { exact: true }).fill(plan);
  await dialog.getByLabel(plots.plotNumber, { exact: true }).fill('12');
  await dialog.getByLabel(plots.district, { exact: true }).fill('حي تجريبي');
  await dialog.getByRole('button', { name: plots.create }).click();
  await expect(page.getByRole('heading', { name: new RegExp(plan) })).toBeVisible();

  await page.getByRole('button', { name: plots.approve }).click();
  await dialog.getByRole('button', { name: strings.common.confirm }).click();
  await expect(page.getByText(plots.approvedDone)).toBeVisible();
  await expect(page.getByRole('button', { name: plots.approve })).toHaveCount(0);
});

test('add a project with an office, a plot and a land number', async ({ page, strings }) => {
  await page.goto('/master/projects');
  const customer = await makeCustomer(page);
  const office = `مكتب تجريبي TEST ${digits(8)}`;
  expect((await post(page, '/api/v1/master/offices/', { name: office })).status()).toBe(201);
  const plan = digits(7);
  const plot = await post(page, '/api/v1/master/plots/', { plan, plot_number: '3' });
  expect(plot.status()).toBe(201);
  const name = `مشروع تجريبي TEST ${digits(8)}`;
  const land = `T-${digits(6)}`;
  const text = strings.master.projects;
  const dialog = page.getByRole('dialog');

  await page.getByRole('button', { name: text.add, exact: true }).click();
  await dialog.getByLabel(text.name, { exact: true }).fill(name);
  await pick(page, dialog, text.customer, `${customer.name} (${customer.code})`, {
    search: customer.name,
  });
  await pick(page, dialog, text.office, office);
  const plotBox = dialog.getByRole('combobox', { name: text.plot, exact: true });
  await plotBox.click();
  await plotBox.fill(plan);
  await page.getByRole('option', { name: new RegExp(plan) }).click();
  await dialog.getByLabel(text.landNumber, { exact: true }).fill(land);
  await dialog.getByRole('button', { name: text.create }).click();

  await expect(page.getByRole('heading', { name })).toBeVisible();
  const main = page.getByRole('main');
  await expect(main).toContainText(land);
  await expect(main.getByRole('link', { name: customer.name })).toBeVisible();
  await expect(main.getByRole('link', { name: office })).toBeVisible();
  await expect(main.getByRole('link', { name: new RegExp(plan) })).toBeVisible();

  // The land number is searchable (D-132).
  await page.goto('/master/projects');
  await page.getByLabel(strings.master.search, { exact: true }).fill(land);
  await expect(page.getByRole('link', { name })).toBeVisible();
});

test.describe('an archived record gets no new links', () => {
  test.use({ allowedConsoleErrors: [/status of 400/] });

  test('archive a customer: pickers and the server refuse it', async ({ page, strings }) => {
    await page.goto('/master/customers');
    const customer = await makeCustomer(page);
    await page.goto(`/master/customers/${String(customer.id)}`);
    await page.getByRole('button', { name: strings.master.archive, exact: true }).click();
    await page.getByRole('dialog').getByRole('button', { name: strings.common.confirm }).click();
    await expect(page.getByText(strings.master.archivedDone)).toBeVisible();
    await expect(page.getByText(strings.master.archivedNotice)).toBeVisible();
    await expect(
      page.getByRole('button', { name: strings.master.projects.add, exact: true }),
    ).toHaveCount(0);

    const text = strings.master.projects;
    await page.goto('/master/projects');
    await page.getByRole('button', { name: text.add, exact: true }).click();
    const box = page
      .getByRole('dialog')
      .getByRole('combobox', { name: text.customer, exact: true });
    await box.click();
    await box.fill(customer.name);
    await expect(
      page.getByRole('listbox', { name: text.customer }).getByText(strings.master.pickerEmpty),
    ).toBeVisible();
    await expect(page.getByRole('option', { name: customer.name })).toHaveCount(0);

    const refused = await post(page, '/api/v1/master/projects/', {
      name: `مشروع تجريبي TEST ${digits(8)}`,
      customer: customer.id,
    });
    expect(refused.status()).toBe(400);
    expect(await refused.text()).toContain('archived');
  });
});

test.describe('a record in use cannot be deleted', () => {
  test.use({ allowedConsoleErrors: [/status of 409/] });

  test('deleting a customer with a project offers to archive instead', async ({
    page,
    strings,
  }) => {
    await page.goto('/master/customers');
    const customer = await makeCustomer(page);
    await makeProject(page, customer);
    await page.goto(`/master/customers/${String(customer.id)}`);

    await page.getByRole('button', { name: strings.master.delete, exact: true }).click();
    const dialog = page.getByRole('dialog');
    await dialog.getByRole('button', { name: strings.master.delete, exact: true }).click();
    await expect(dialog.getByText(strings.errors.in_use)).toBeVisible();
    await dialog.getByRole('button', { name: strings.master.archiveInstead }).click();
    await expect(page.getByText(strings.master.archivedNotice)).toBeVisible();
  });
});
