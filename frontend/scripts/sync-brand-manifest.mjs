// Copies the brand asset manifest (the record of the three approved originals and their
// derivatives) into the frontend so the About page can show provenance at run time.
import { copyFileSync, mkdirSync } from 'node:fs';
import { dirname, resolve } from 'node:path';

const root = resolve(import.meta.dirname, '..');
const src = resolve(root, '..', 'data', 'docs', 'brand_asset_manifest.json');
const dest = resolve(root, 'public', 'brand', 'brand_asset_manifest.json');
mkdirSync(dirname(dest), { recursive: true });
copyFileSync(src, dest);
console.log(`brand manifest -> ${dest}`);
