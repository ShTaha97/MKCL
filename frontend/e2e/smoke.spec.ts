// P0-T07 end-to-end smoke suite (written first, by Opus).
// Runs once per Playwright project: `ar-rtl` and `en-ltr` (D-035). Every visible string comes
// from the real locale files through the `strings` fixture, so the same test covers both languages.
// The `fixtures` module also fails any test that logs a console error or an uncaught page error.
import { expect, test } from './fixtures';

test.describe('app shell smoke', () => {
  test('home loads in the project language and direction', async ({ page, lang, strings }) => {
    await page.goto('/');

    await expect(page.getByRole('heading', { level: 1, name: strings.app.name })).toBeVisible();
    await expect(page.locator('html')).toHaveAttribute('lang', lang);
    await expect(page.locator('html')).toHaveAttribute('dir', lang === 'ar' ? 'rtl' : 'ltr');
  });

  test('the live backend reports online through the Vite proxy', async ({ page, strings }) => {
    const health = page.waitForResponse('**/api/v1/health/');
    await page.goto('/');

    expect((await health).status()).toBe(200);
    await expect(page.getByRole('status')).toContainText(strings.system.online);
  });

  test('switching language flips direction and survives a reload', async ({
    page,
    lang,
    strings,
  }) => {
    const other = lang === 'ar' ? 'en' : 'ar';
    await page.goto('/');

    await page.getByRole('button', { name: strings.language.switchTo }).click();

    await expect(page.locator('html')).toHaveAttribute('lang', other);
    await expect(page.locator('html')).toHaveAttribute('dir', other === 'ar' ? 'rtl' : 'ltr');
    await page.reload();
    await expect(page.locator('html')).toHaveAttribute('lang', other);
  });

  test('dark mode toggles and survives a reload', async ({ page, strings }) => {
    await page.goto('/');
    const root = page.locator('html');
    await expect(root).toHaveAttribute('data-mantine-color-scheme', 'light');

    await page.getByRole('button', { name: strings.colorScheme.toDark }).click();
    await expect(root).toHaveAttribute('data-mantine-color-scheme', 'dark');

    await page.reload();
    await expect(root).toHaveAttribute('data-mantine-color-scheme', 'dark');
    await page.getByRole('button', { name: strings.colorScheme.toLight }).click();
    await expect(root).toHaveAttribute('data-mantine-color-scheme', 'light');
  });

  test('desktop shows the navigation rail with every item', async ({ page, strings }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/');

    const nav = page.getByRole('navigation', { name: strings.nav.label });
    await expect(nav.getByText(strings.nav.home, { exact: true })).toBeVisible();
    await expect(page.getByRole('button', { name: strings.nav.open })).toBeHidden();
  });

  test('phone hides the rail behind a menu button that opens it', async ({ page, strings }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('/');

    const open = page.getByRole('button', { name: strings.nav.open });
    await expect(open).toBeVisible();
    await open.click();

    await expect(
      page
        .getByRole('navigation', { name: strings.nav.label })
        .getByText(strings.nav.home, { exact: true }),
    ).toBeVisible();
  });

  test('no horizontal scrolling at phone, tablet and desktop widths', async ({ page }) => {
    for (const width of [390, 820, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      await page.goto('/');
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      expect(overflow, `horizontal overflow at ${String(width)}px`).toBeLessThanOrEqual(0);
    }
  });

  test('home matches the visual baseline', async ({ page, strings }) => {
    // Fixed counts: the real ones grow with every journey that adds a report.
    await page.route('**/api/v1/barcode/dashboard/', (route) =>
      route.fulfill({
        json: {
          reports: 36,
          by_status: { '1': 10, '3': 9, '4': 3, '5': 8, '7': 6 },
          my_tasks: 4,
          customers: 25,
          projects: 18,
          users: 5,
        },
      }),
    );
    await page.route('**/api/v1/notifications/unread-count/', (route) =>
      route.fulfill({ json: { unread: 0 } }),
    );
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/');
    await expect(page.getByRole('status')).toContainText(strings.system.online);
    await expect(
      page.getByRole('heading', { name: strings.barcode.dashboard.title }),
    ).toBeVisible();

    await expect(page).toHaveScreenshot('home.png', { fullPage: true });
  });
});
