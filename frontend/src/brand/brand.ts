/**
 * VECTORA brand constants - the single place that names the three approved assets.
 *
 * Originals are kept byte-identical under public/brand/originals/ (hashes in
 * data/docs/brand_asset_manifest.json). Derivatives under public/brand/ are
 * aspect-preserving LANCZOS resizes produced by scripts/derive_brand_assets.py:
 * never cropped, recoloured or stretched.
 */
export const BRAND = {
  name: 'VECTORA',
  tagline: 'Engineering Intelligence from Health Data',
  palette: {
    midnight: '#03102b',
    deepNavy: '#0b2a4a',
    milk: '#f6f1ea',
    white: '#ffffff',
  },
  assets: {
    /** primary identity: icons, favicons, repository branding */
    square: {
      original: '/brand/originals/Vectora_logo-1;1.png',
      sizes: {
        32: '/brand/vectora-square-32.png',
        180: '/brand/vectora-square-180.png',
        192: '/brand/vectora-square-192.png',
        512: '/brand/vectora-square-512.png',
      },
    },
    /** 16:9 banner (natural 3:1 pixels): GitHub README and landing hero */
    banner: {
      original: '/brand/originals/Vectora_banner-16;9.png',
      1600: '/brand/vectora-banner-1600.png',
    },
    /** transparent background wordmark: header and footer, light surfaces only */
    wordmark: {
      original: '/brand/originals/transparent_background_logo_the_same_vectoratm.png',
      900: '/brand/vectora-wordmark-900.png',
    },
  },
} as const;

/** Every original asset path (used by tests and the About page to prove the build ships them). */
export const ORIGINAL_ASSETS = [
  BRAND.assets.square.original,
  BRAND.assets.banner.original,
  BRAND.assets.wordmark.original,
] as const;
