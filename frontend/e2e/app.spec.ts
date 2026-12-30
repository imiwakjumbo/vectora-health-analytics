// End-to-end behaviour against the API seeded with SYNTHETIC demo data (see `vectora demo-seed`).
import { expect, test } from '@playwright/test';

test('home shows banner, headline counts, coverage statement and synthetic labelling', async ({
  page,
}) => {
  await page.goto('/', { waitUntil: 'networkidle' });
  await expect(page.getByRole('heading', { level: 1 })).toContainText('UK public-health data');
  await expect(page.locator('.hero img')).toBeVisible();
  await expect(page.getByText(/Synthetic demonstration source/i).first()).toBeVisible();
  await expect(
    page.getByText('England-only series are never presented as UK-wide').first(),
  ).toBeVisible();
  await expect(page.getByText(/Not clinical advice/i).first()).toBeVisible();
  // the h1 lives in the hero, which is part of the main landmark
  await expect(page.locator('main h1')).toHaveCount(1);
});

test('explore: ranking chart, data table, area link to trends, period summary', async ({
  page,
}) => {
  await page.goto('/explore', { waitUntil: 'networkidle' });
  await expect(page.locator('main h1')).toHaveText('Explore an indicator');
  await expect(page.getByLabel('Indicator', { exact: true })).toBeVisible();
  await page.getByRole('img', { name: /Bar chart of/ }).waitFor();
  // every chart has an accessible summary and a data table behind a toggle
  await page.getByText('View data table').first().click();
  await expect(page.locator('details.data-table[open] table').first()).toBeVisible();
  await expect(
    page.locator('details.data-table[open] table').first().locator('caption'),
  ).toContainText('by area');
  const areaLink = page
    .locator('details.data-table[open] table a', { hasText: 'Synthetic Area 01' })
    .first();
  await areaLink.click();
  await expect(page).toHaveURL(/\/trends\?ind=/);
  await expect(page.getByRole('img', { name: /Time series for/ })).toBeVisible();
});

test('trends: several areas on one chart, statistics and a preserved gap', async ({ page }) => {
  await page.goto('/trends?geo=E06000002,E06000003', { waitUntil: 'networkidle' });
  const chart = page.getByRole('img', { name: /Time series for 2 areas/ });
  await expect(chart).toBeVisible();
  // Synthetic Area 02 has a synthetic suppressed period in 2013/2014 (area index 3 => suppressed)
  await expect(page.getByRole('heading', { name: 'Synthetic Area 03' })).toBeVisible();
  await expect(page.locator('article', { hasText: 'Synthetic Area 03' })).toContainText(
    'Suppressed',
  );
  // add a third area via the popular starting points / add button
  await page.getByRole('button', { name: /^Add / }).click();
  await expect(page.getByRole('img', { name: /Time series for 3 areas/ })).toBeVisible();
});

test('compare: ranked table with status badges and CSV export link', async ({ page }) => {
  await page.goto('/compare', { waitUntil: 'networkidle' });
  // the ranking table sits behind the chart's "View data table" toggle (closed by default)
  await page
    .getByRole('button', { name: /View data table/ })
    .or(page.getByText('View data table'))
    .first()
    .click();
  const table = page.getByRole('table', { name: /by area/ }).first();
  await expect(table).toBeVisible();
  await expect(table.locator('thead th').first()).toContainText('Rank');
  await expect(table.locator('tbody tr').first()).toContainText('Synthetic Area');
  await expect(table.locator('.badge.observed').first()).toBeVisible();
  await expect(page.locator('a[href*="/api/v1/exports/comparison.csv"]').first()).toBeVisible();
});

test('relationships: statistics, scatter and non-causal warning', async ({ page }) => {
  await page.goto('/relationships', { waitUntil: 'networkidle' });
  await expect(page.getByText('Pearson r').first()).toBeVisible();
  await expect(page.getByText(/Correlation is not causation/i).first()).toBeVisible();
  await page.getByRole('img', { name: /Scatter of \d+ areas/ }).waitFor();
});

test('forecast: decisions, fold table, gated language, CSV', async ({ page }) => {
  await page.goto('/forecast', { waitUntil: 'networkidle' });
  // the promotion rule is stated on the page before any run is shown
  await expect(page.getByText(/promoted only if MAE beats naive/i).first()).toBeVisible();
  // in the demo only the synthetic "65 and over" series earns promotion: select it to see
  // a promoted run with its backtest folds
  await page.getByLabel('Indicator', { exact: true }).selectOption('DEMO_SYNTHETIC:pct-65-plus');
  await expect(page.getByText(/promote only if drift MAE/i).first()).toBeVisible();
  await expect(page.getByText(/folds won/).first()).toBeVisible();
  await expect(page.getByText(/No prediction interval is produced/i).first()).toBeVisible();
  await page.getByLabel('Decision', { exact: true }).selectOption('ineligible');
  await expect(
    page.getByText(/ineligible: fewer than 12 annual observations/i).first(),
  ).toBeVisible();
  await page.getByLabel('Decision', { exact: true }).selectOption('rejected');
  // no run of this indicator was rejected: the empty state says so rather than showing nothing
  await expect(page.getByText('No runs for this filter')).toBeVisible();
  await expect(page.locator('a[href*="/api/v1/exports/forecasts.csv"]').first()).toBeVisible();
});

test('coverage: status grid with text alternatives, terminated-area note', async ({ page }) => {
  await page.goto('/coverage', { waitUntil: 'networkidle' });
  const grid = page.getByRole('table', { name: 'Area by period data-status grid' }).first();
  await expect(grid).toBeVisible();
  await expect(grid.locator('tbody tr').first()).toContainText('observed');
  await expect(page.getByText(/Codes terminated by boundary changes/i).first()).toBeVisible();
  await expect(page.getByText(/register coverage only/i).first()).toBeVisible();
});

test('international: synthetic World Bank stand-in, separation notice', async ({ page }) => {
  await page.goto('/international', { waitUntil: 'networkidle' });
  await expect(page.getByText('Not comparable with UK local series.')).toBeVisible();
  await expect(page.getByText(/synthetic/i).first()).toBeVisible();
  await page.getByRole('img', { name: /World Bank .* for 7 countries/ }).waitFor();
});

test('data catalogue: sources, ingestion runs, snapshots, findings and analyses', async ({
  page,
}) => {
  await page.goto('/data', { waitUntil: 'networkidle' });
  await expect(
    page.getByText('Synthetic demonstration source (not real observations)').first(),
  ).toBeVisible();
  await page.getByRole('button', { name: 'Runs' }).click();
  await expect(page.locator('table', { hasText: 'Ingestion runs' })).toContainText('demo-seed');
  await page.getByRole('button', { name: 'Snapshots' }).click();
  await expect(page.locator('table', { hasText: 'Raw snapshots' })).toContainText(
    'demo_life-expectancy',
  );
  await page.getByRole('button', { name: 'Findings' }).click();
  await expect(page.locator('table', { hasText: 'Data quality findings' })).toContainText(
    'unknown_geography',
  );
  await page.getByRole('button', { name: 'Analyses' }).click();
  await expect(page.locator('table', { hasText: 'Persisted analysis runs' })).toBeVisible();
});

test('methods and exports pages render their reference content', async ({ page }) => {
  await page.goto('/methods', { waitUntil: 'networkidle' });
  await expect(page.getByText('Hyndman & Fan type 7').first()).toBeVisible();
  await page.goto('/exports', { waitUntil: 'networkidle' });
  await expect(page.getByText('Available exports')).toBeVisible();
  await expect(page.locator('a[href*="/api/v1/exports/forecasts.csv"]').first()).toBeVisible();
});

test('an unknown indicator id falls back to a valid indicator without crashing', async ({
  page,
}) => {
  await page.goto('/compare?ind=DEMO_SYNTHETIC:nope&nation=E92000001', {
    waitUntil: 'networkidle',
  });
  await expect(page.locator('main h1')).toHaveText('Compare areas');
  await expect(page.getByRole('img', { name: /areas; median/ })).toBeVisible();
});

test('an API error surfaces as an error state that names the request id', async ({ page }) => {
  // a 422 in the backend's real error envelope, replayed by the test
  await page.route('**/api/v1/compare?*', (route) =>
    route.fulfill({
      status: 422,
      contentType: 'application/json',
      headers: { 'x-request-id': 'e2e-req-422' },
      body: JSON.stringify({
        error: {
          code: 'VALIDATION_ERROR',
          message: 'Invalid or missing parameter: query.period_start',
          request_id: 'e2e-req-422',
          details: {
            errors: [{ field: 'query.period_start', message: 'Input should be a valid integer' }],
          },
        },
      }),
    }),
  );
  await page.goto('/compare?ind=DEMO_SYNTHETIC:life-expectancy&nation=E92000001', {
    waitUntil: 'networkidle',
  });
  const alert = page.getByRole('alert').first();
  await expect(alert).toBeVisible();
  await expect(alert).toContainText('e2e-req-422');
  await expect(alert).toContainText('VALIDATION_ERROR');
});

test('404 route renders a titled page', async ({ page }) => {
  await page.goto('/no-such-page', { waitUntil: 'networkidle' });
  await expect(page.getByRole('heading', { name: 'Page not found' })).toBeVisible();
});

test('mobile navigation opens, navigates and closes', async ({ page, isMobile }) => {
  test.skip(!isMobile, 'mobile only');
  await page.goto('/', { waitUntil: 'networkidle' });
  await page.getByRole('button', { name: 'Menu' }).click();
  await expect(page.getByRole('button', { name: 'Close menu' })).toHaveAttribute(
    'aria-expanded',
    'true',
  );
  const coverage = page.getByRole('link', { name: 'UK coverage', exact: true });
  await expect(coverage).toBeVisible();
  await coverage.click();
  await expect(page).toHaveURL(/\/coverage$/);
  await expect(page.locator('main h1')).toHaveText('UK coverage and missingness');
});

test('charts never rely on colour alone: status is written in the data table', async ({ page }) => {
  await page.goto('/trends?geo=E06000003', { waitUntil: 'networkidle' });
  await page.getByText('View data table').first().click();
  const statusCells = page.locator('details.data-table[open] td .badge');
  const labels = await statusCells.allTextContents();
  expect(labels.some((l) => l.trim() === 'Suppressed')).toBeTruthy();
  expect(labels.some((l) => l.trim() === 'Observed')).toBeTruthy();
});
