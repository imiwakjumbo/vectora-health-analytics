// Evidence screenshots of the production build (requires `npm run build` and a server on
// BASE_URL, e.g. `npx vite preview` proxied to an API seeded with `vectora demo-seed`).
//
//   node scripts/screenshots.mjs [baseUrl] [outDir]
//
// Produces: one desktop capture per route, brand crops (header, hero, footer) at 2x, mobile
// captures (home, open menu, compare) and prints the geometry of every brand image it finds.
import { mkdirSync } from 'node:fs';
import { resolve } from 'node:path';
import { chromium } from '@playwright/test';

const BASE = process.argv[2] ?? 'http://127.0.0.1:4173';
const OUT = resolve(process.argv[3] ?? '/tmp/render/shots');
mkdirSync(OUT, { recursive: true });

const ROUTES = [
  ['/', 'home'],
  ['/explore', 'explore'],
  ['/compare', 'compare'],
  ['/trends', 'trends'],
  ['/relationships', 'relationships'],
  ['/forecast', 'forecast'],
  ['/coverage', 'coverage'],
  ['/international', 'international'],
  ['/data', 'data'],
  ['/methods', 'methods'],
  ['/exports', 'exports'],
  ['/about', 'about'],
  ['/no-such-page', 'not-found'],
];

const browser = await chromium.launch();
const problems = [];
const watch = (page) => {
  page.on('console', (m) => {
    if (m.type() === 'error') problems.push(`console: ${m.text().slice(0, 200)}`);
  });
  page.on('pageerror', (e) => problems.push(`pageerror: ${String(e).slice(0, 300)}`));
  page.on('requestfailed', (r) => problems.push(`requestfailed: ${r.url()}`));
  page.on('response', (r) => {
    if (r.status() >= 400) problems.push(`http ${r.status()}: ${r.url()}`);
  });
};

// desktop: one full-page capture per route
const desktop = await browser.newContext({
  viewport: { width: 1280, height: 900 },
  reducedMotion: 'reduce',
});
const page = await desktop.newPage();
watch(page);
for (const [route, name] of ROUTES) {
  await page.goto(`${BASE}${route}`, { waitUntil: 'networkidle' });
  await page.waitForTimeout(600);
  await page.screenshot({ path: `${OUT}/${name}.png`, fullPage: true });
  console.log(`${route} -> "${await page.title()}"`);
}

// brand crops at 2x with the geometry of every brand image
const brandCtx = await browser.newContext({
  viewport: { width: 1280, height: 900 },
  reducedMotion: 'reduce',
  deviceScaleFactor: 2,
});
const brand = await brandCtx.newPage();
watch(brand);
await brand.goto(`${BASE}/`, { waitUntil: 'networkidle' });
await brand.locator('header.site-header').screenshot({ path: `${OUT}/brand_header.png` });
await brand.locator('.hero').screenshot({ path: `${OUT}/brand_hero.png` });
await brand.locator('footer.site-footer').screenshot({ path: `${OUT}/brand_footer.png` });
await brand.goto(`${BASE}/about`, { waitUntil: 'networkidle' });
await brand.locator('#main').screenshot({ path: `${OUT}/brand_about_assets.png` });
const geometry = async (selector) =>
  brand.locator(selector).evaluateAll((imgs) =>
    imgs.map((i) => ({
      src: i.getAttribute('src'),
      alt: i.getAttribute('alt'),
      rendered: [i.clientWidth, i.clientHeight],
      natural: [i.naturalWidth, i.naturalHeight],
      loaded: i.complete && i.naturalWidth > 0,
    })),
  );
await brand.goto(`${BASE}/`, { waitUntil: 'networkidle' });
const report = {
  header: await geometry('header img'),
  hero: await geometry('.hero img'),
  footer: await geometry('footer img'),
  favicons: await brand
    .locator('link[rel~="icon"], link[rel="apple-touch-icon"]')
    .evaluateAll((ls) => ls.map((l) => l.getAttribute('href'))),
};
console.log(JSON.stringify(report, null, 1));

// mobile
const mobile = await browser.newContext({
  viewport: { width: 390, height: 844 },
  reducedMotion: 'reduce',
  isMobile: true,
  hasTouch: true,
});
const phone = await mobile.newPage();
watch(phone);
await phone.goto(`${BASE}/`, { waitUntil: 'networkidle' });
await phone.screenshot({ path: `${OUT}/mobile_home.png` });
await phone.getByRole('button', { name: 'Menu' }).click();
await phone.waitForTimeout(200);
await phone.screenshot({ path: `${OUT}/mobile_menu.png` });
await phone.goto(`${BASE}/compare`, { waitUntil: 'networkidle' });
await phone.screenshot({ path: `${OUT}/mobile_compare.png` });

await browser.close();
if (problems.length) {
  console.log('PROBLEMS:');
  for (const p of [...new Set(problems)]) console.log(' ', p);
  process.exitCode = 1;
} else {
  console.log('No console errors, failed requests or 4xx/5xx responses.');
}
