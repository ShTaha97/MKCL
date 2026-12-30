import type { Locator, Page } from '@playwright/test';

/** Chooses from a searchable select: a master-data picker, or a fixed list of choices. */
export async function pick(
  page: Page,
  scope: Page | Locator,
  label: string,
  option: string,
  { search = option }: { search?: string } = {},
) {
  const box = scope.getByRole('combobox', { name: label, exact: true });
  await box.click();
  await box.fill(search);
  await page.getByRole('option', { name: option }).click();
}
