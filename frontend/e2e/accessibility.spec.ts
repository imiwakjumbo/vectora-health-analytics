// Automated WCAG 2.2 A/AA checks on every page, desktop and mobile (axe-core).
import { AxeBuilder } from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

const ROUTES = [
  '/',
  '/explore',
  '/compare',
  '/trends?geo=E06000001,E06000002',
  '/relationships',
  '/forecast',
  '/coverage',
  '/international',
  '/data',
  '/methods',
  '/exports',
  '/about',
  '/no-such-page',
];

for (const route of ROUTES) {
  test(`no WCAG 2.2 A/AA violations: ${route}`, async ({ page }) => {
    await page.goto(route, { waitUntil: 'networkidle' });
    // charts load asynchronously; give the API-driven content time to settle
    await page.waitForTimeout(400);
    const results = await new AxeBuilder({ page })
      .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
      .analyze();
    const compact = results.violations.map((v) => ({
      id: v.id,
      impact: v.impact,
      help: v.help,
      nodes: v.nodes.slice(0, 3).map((n) => n.target.join(' ')),
    }));
    expect(compact, JSON.stringify(compact, null, 1)).toEqual([]);
  });

  test(`landmarks, title and skip link: ${route}`, async ({ page }) => {
    await page.goto(route, { waitUntil: 'networkidle' });
    await expect(page).toHaveTitle(/VECTORA/);
    await expect(page.locator('main h1')).toHaveCount(1);
    await expect(page.getByRole('main')).toHaveCount(1);
    await expect(page.getByRole('banner')).toHaveCount(1);
    await expect(page.getByRole('contentinfo')).toHaveCount(1);
    await expect(page.getByRole('navigation', { name: 'Primary', exact: true })).toHaveCount(1);
    // Tab moves focus to the skip link first; activating it moves focus to <main>
    await page.keyboard.press('Tab');
    const skip = page.getByRole('link', { name: 'Skip to main content' });
    await expect(skip).toBeFocused();
    await page.keyboard.press('Enter');
    await expect(page.getByRole('main')).toBeFocused();
  });

  test(`every image has an accessible name or is decorative: ${route}`, async ({ page }) => {
    await page.goto(route, { waitUntil: 'networkidle' });
    const images = page.locator('img');
    const n = await images.count();
    for (let i = 0; i < n; i++) {
      const img = images.nth(i);
      const alt = await img.getAttribute('alt');
      const hidden = await img.getAttribute('aria-hidden');
      expect(
        alt !== null || hidden === 'true',
        `img ${i} (${await img.getAttribute('src')}) needs alt or aria-hidden`,
      ).toBeTruthy();
    }
  });
}
