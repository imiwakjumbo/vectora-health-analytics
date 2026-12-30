// Brand integration evidence (automated): the three approved assets are referenced by the
// production build from the documented places and are loaded unaltered (natural ratio kept).
import { expect, test, type Page } from '@playwright/test';

const ROOT = '/brand';
const ORIGINALS = [
  `${ROOT}/originals/Vectora_logo-1;1.png`,
  `${ROOT}/originals/Vectora_banner-16;9.png`,
  `${ROOT}/originals/transparent_background_logo_the_same_vectoratm.png`,
];

test.describe('approved brand assets', () => {
  test('all three originals ship in the build and are byte-served as PNG', async ({ request }) => {
    for (const path of ORIGINALS) {
      const res = await request.get(path);
      expect(res.status(), path).toBe(200);
      expect(res.headers()['content-type']).toContain('image/png');
    }
  });

  test('square asset is the favicon / icon set (primary identity)', async ({ page }) => {
    await page.goto('/');
    const icons = await page
      .locator('link[rel~="icon"], link[rel="apple-touch-icon"]')
      .evaluateAll((ls) => (ls as HTMLLinkElement[]).map((l) => l.getAttribute('href') ?? ''));
    expect(icons).toEqual([
      '/brand/vectora-square-32.png',
      '/brand/vectora-square-192.png',
      '/brand/vectora-square-512.png',
      '/brand/vectora-square-180.png',
    ]);
    for (const href of icons) expect((await page.request.get(href)).status()).toBe(200);
    const manifest = await (await page.request.get('/site.webmanifest')).json();
    expect(manifest.icons.map((i: { sizes: string }) => i.sizes)).toEqual(['192x192', '512x512']);
  });

  test('transparent wordmark sits in the header and footer, on light surfaces only', async ({
    page,
  }) => {
    await page.goto('/', { waitUntil: 'networkidle' });
    const header = page.getByRole('banner');
    const footer = page.getByRole('contentinfo');
    const headerImg = header.locator('img').first();
    const footerImg = footer.locator('img').first();
    await expect(headerImg).toHaveAttribute('src', '/brand/vectora-wordmark-900.png');
    await expect(footerImg).toHaveAttribute('src', '/brand/vectora-wordmark-900.png');
    for (const [img, surface] of [
      [headerImg, 'header'],
      [footerImg, 'footer'],
    ] as const) {
      const box = await img.boundingBox();
      expect(box, surface).not.toBeNull();
      expect(box!.width! / box!.height!).toBeCloseTo(3, 1); // 2172x724 kept
    }
    // the surfaces behind the wordmark are light (milk #f6f1ea), never navy
    const bg = async (locator: ReturnType<Page['locator']>) =>
      locator.evaluate((el) =>
        getComputedStyle(el).backgroundColor.match(/\d+/g)!.map(Number).join(','),
      );
    expect(await bg(header)).toBe('246,241,234');
    expect(await bg(footer)).toBe('246,241,234');
  });

  test('16:9 banner is the landing hero at its natural 3:1 pixel ratio, uncropped', async ({
    page,
  }) => {
    await page.goto('/', { waitUntil: 'networkidle' });
    const hero = page.locator('.hero img').first();
    await expect(hero).toHaveAttribute('src', '/brand/vectora-banner-1600.png');
    const natural = await hero.evaluate((i) => ({
      nw: (i as HTMLImageElement).naturalWidth,
      nh: (i as HTMLImageElement).naturalHeight,
      w: i.clientWidth,
      h: i.clientHeight,
      fit: getComputedStyle(i).objectFit,
    }));
    expect(natural.nw).toBe(1600);
    expect(natural.nh).toBe(533);
    expect(natural.fit).toBe('contain');
    expect(natural.w / natural.h).toBeCloseTo(3, 1);
  });

  test('About page shows all three originals with their manifest hashes and they load', async ({
    page,
  }) => {
    await page.goto('/about', { waitUntil: 'networkidle' });
    for (const path of ORIGINALS) {
      await expect(page.locator(`img[src="${path}"]`)).toHaveCount(1);
    }
    await expect(page.getByText(/098010fe1c5b0378/)).toHaveCount(1);
    await expect(page.getByText(/764509f53a57346/)).toHaveCount(1);
    await expect(page.getByText(/0200a12e8adcb177/)).toHaveCount(1);
    const list = page.getByRole('list', { name: '' }).filter({ hasText: 'Loaded' });
    await expect(list).toContainText('Loaded: /brand/originals/Vectora_logo-1;1.png (1254×1254)');
    await expect(list).toContainText('Loaded: /brand/originals/Vectora_banner-16;9.png (2172×724)');
    await expect(list).toContainText(
      'Loaded: /brand/originals/transparent_background_logo_the_same_vectoratm.png (2172×724)',
    );
  });
});
