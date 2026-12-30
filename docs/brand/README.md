# VECTORA brand asset audit

The three approved VECTORA assets are used exactly as supplied: the originals are stored
byte-identical in the repository and the production build, and the only derivatives are
aspect-preserving LANCZOS resizes produced by `scripts/derive_brand_assets.py`. No replacement
logo, alternative wordmark or additional branding concept was created; nothing is stretched,
cropped, recoloured or otherwise distorted.

## The three originals

Recorded in `data/docs/brand_asset_manifest.json` (copied into the build as
`public/brand/brand_asset_manifest.json` and shown at run time on the About page).

| Role | File (repository path) | Pixels | Mode | sha256 |
| --- | --- | --- | --- | --- |
| Square logo (primary identity) | `frontend/public/brand/originals/Vectora_logo-1;1.png` | 1254 × 1254 | RGB | `098010fe1c5b037896737ed16042e035348d2eb8ca2743e1d9eb934128b51ef2` |
| Banner | `frontend/public/brand/originals/Vectora_banner-16;9.png` | 2172 × 724 | RGB | `764509f53a573463c31ece0bd8601f8d621cd686e7489ab4de5d24ebd3991634` |
| Transparent-background wordmark | `frontend/public/brand/originals/transparent_background_logo_the_same_vectoratm.png` | 2172 × 724 | RGBA | `0200a12e8adcb177d81390626e4783c3980e4da7522498ec2f6f21e5ebb46551` |

Note on the banner: despite the "16;9" in its file name, the pixels are 2172 × 724, a natural
ratio of 3 : 1. The application keeps that natural ratio (`aspect-ratio: 2172 / 724`,
`object-fit: contain`), so the image is never letterboxed into 16:9 or cropped.

The transparent wordmark has midnight-navy lettering (dominant opaque colour `#011127`) on a
transparent background: only 0.16% of its pixels are fully opaque. It is therefore placed only
on light surfaces (milk `#f6f1ea`), never on the navy hero, where it would be illegible.

## Where each asset is used

| Asset | Repository path | Frontend component / file | GitHub README section |
| --- | --- | --- | --- |
| Square logo | `frontend/public/brand/originals/Vectora_logo-1;1.png` (derivatives `vectora-square-{32,180,192,512}.png`) | `frontend/index.html`: favicon set 32/192/512 and Apple touch icon 180 (`Mark variant="square"` in `src/components/brand/Mark.tsx`, `SquareMark`); `frontend/public/site.webmanifest` icons 192/512; `src/pages/AboutPage.tsx` shows the original | Top of the page (96 × 96, ratio preserved) |
| Banner | `frontend/public/brand/originals/Vectora_banner-16;9.png` (derivative `vectora-banner-1600.png`, 1600 × 533) | `src/components/brand/Hero.tsx`: landing hero, `<img width="2172" height="724" sizes="…">` with `object-fit: contain`; `src/pages/AboutPage.tsx` shows the original | Hero image under the title |
| Transparent wordmark | `frontend/public/brand/originals/transparent_background_logo_the_same_vectoratm.png` (derivative `vectora-wordmark-900.png`, 900 × 300) | `src/components/brand/Header.tsx` (56 px high home link, on the milk header bar) and `src/components/brand/Footer.tsx` (on the milk footer); `src/pages/AboutPage.tsx` shows the original | - |

The asset constants live in one place, `frontend/src/brand/brand.ts` (`BRAND.assets`,
`ORIGINAL_ASSETS`); no component hard-codes an asset path. The palette sampled from the assets is
defined in `frontend/src/styles/global.css`: midnight navy `#03102b`, deep navy `#0b2a4a`,
milk `#f6f1ea`, white.

## Evidence that the integration works

Automated (`frontend/e2e/brand.spec.ts`, run on desktop and mobile against the production build):

1. all three originals are served from the build as `image/png` with HTTP 200;
2. the square asset is the favicon set, in the documented order, and the manifest lists
   192 and 512 pixel icons;
3. the transparent wordmark sits in the header and the footer at a 3 : 1 rendered ratio on a
   milk (`246,241,234`) surface;
4. the banner is the landing hero with natural size 1600 × 533 and `object-fit: contain`;
5. the About page shows all three originals with their manifest hashes and reports each as loaded
   at its intrinsic size.

In addition, the axe-core audit (`e2e/accessibility.spec.ts`) requires every `img` to carry an
accessible name or be marked decorative.

Visual evidence, captured from the deployed build (API process serving `frontend/dist`) with
`frontend/scripts/screenshots.mjs`; the script also fails on any console error, failed request or
4xx/5xx response and there were none:

| Screenshot | Shows |
| --- | --- |
| ![Header](screenshots/header-wordmark-1280.png) | Header: transparent wordmark on milk, primary navigation, API status |
| ![Hero](screenshots/hero-banner-1280.png) | Landing hero: the banner at its natural 3:1 ratio, headline, non-clinical notice |
| ![Footer](screenshots/footer-wordmark-1280.png) | Footer: the wordmark again, licence statement, notice |
| ![About](screenshots/about-original-assets-1280.png) | About page: the three originals, roles, sha256 prefixes, "Loaded" checks |
| ![Home](screenshots/home-1280-full.png) | Full landing page at 1280 px |
| ![Mobile](screenshots/mobile-home-390.png) | Header and hero at 390 px |
| ![Mobile menu](screenshots/mobile-menu-390.png) | Disclosure navigation open at 390 px |

## Rules for future changes

- Never edit the originals in place. A new approved asset arrives as a new file and the
  manifest is regenerated.
- Derivatives are produced only by `scripts/derive_brand_assets.py` (uniform scale, no crop).
- The wordmark stays on light surfaces; the square logo is the only asset used for favicons and
  repository branding.
- The contrast tests (`frontend/src/brand/contrast.test.ts`) check every text/background pair in
  the stylesheets against WCAG AA; keep new colours within those pairs.
