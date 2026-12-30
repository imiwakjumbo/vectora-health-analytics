// Colour-contrast checks against the real stylesheets (not a copy of the values): every text
// colour the CSS pairs with a solid background must meet WCAG 2.2 AA (>= 4.5:1) for text.
import { describe, expect, it } from 'vitest';
import { contrastRatio } from './contrast';
// the real stylesheets, loaded as text so the checks cannot drift from the values in use
import brandCss from '../styles/brand.css?raw';
import chartsCss from '../styles/charts.css?raw';
import componentsCss from '../styles/components.css?raw';
import globalCss from '../styles/global.css?raw';

const css = [globalCss, componentsCss, brandCss, chartsCss].join('\n');

const tokens = new Map<string, string>();
for (const m of css.matchAll(/^\s*(--[\w-]+):\s*(#[0-9a-fA-F]{6})\s*;/gm)) {
  tokens.set(m[1], m[2].toLowerCase());
}

function resolve(value: string | undefined): string | null {
  if (!value) return null;
  const v = value.trim();
  if (v.startsWith('var(')) return tokens.get(v.slice(4, -1)) ?? null;
  return /^#[0-9a-fA-F]{6}$/.test(v) ? v.toLowerCase() : null;
}

describe('design tokens', () => {
  it('expose the approved palette (midnight navy, deep navy, milk, white)', () => {
    expect(tokens.get('--navy-midnight')).toBe('#03102b');
    expect(tokens.get('--navy-deep')).toBe('#0b2a4a');
    expect(tokens.get('--milk')).toBe('#f6f1ea');
    expect(tokens.get('--white')).toBe('#ffffff');
  });

  it('steel-light is below AA on white and is therefore never used as a text colour', () => {
    const steelLight = tokens.get('--steel-light')!;
    expect(contrastRatio(steelLight, '#ffffff')).toBeLessThan(4.5);
    expect(css).not.toMatch(/color:\s*var\(--steel-light\)/);
    expect(css).not.toMatch(/fill:\s*var\(--steel-light\)/);
  });
});

describe('text colours on their declared surfaces (>= 4.5:1)', () => {
  const bg = (value: string) => (value.startsWith('--') ? tokens.get(value)! : value);
  const onWhite = ['--navy-midnight', '--navy-deep', '--navy-ink', '--steel', '--accent'];
  const lightSurfaces = ['--white', '--milk', '--milk-deep', '--accent-soft'];

  for (const fg of onWhite) {
    for (const surface of lightSurfaces) {
      it(`${fg} on ${surface}`, () => {
        expect(contrastRatio(bg(fg), bg(surface)), `${fg} on ${surface}`).toBeGreaterThanOrEqual(
          4.5,
        );
      });
    }
  }

  // table row hover, notice tints and the hero gradient (lighter end: deep navy)
  const pairs: [string, string, string][] = [
    ['--navy-midnight', '#fff4e5', 'notice.warn text'],
    ['--navy-midnight', '#fdecec', 'notice.danger text'],
    ['--navy-midnight', '#e8f5ee', 'notice.ok text'],
    ['--navy-ink', '#f7f9fc', 'table row hover'],
    ['--white', '--navy-deep', 'primary button, active nav link, hero heading'],
    ['--white', '--navy-midnight', 'button hover'],
    ['--on-navy', '--navy-deep', 'hero copy on deep navy'],
    ['--on-navy', '--navy-midnight', 'hero copy on midnight'],
    ['--on-navy-muted', '--navy-deep', 'hero caption on the lighter end of the gradient'],
    ['#cfe3f7', '--navy-deep', 'hero links'],
    ['--steel', '--accent-soft', 'chart captions on tinted surfaces'],
  ];
  for (const [fg, surface, what] of pairs) {
    it(`${what}: ${fg} on ${surface}`, () => {
      expect(contrastRatio(bg(fg), bg(surface)), what).toBeGreaterThanOrEqual(4.5);
    });
  }
});

describe('stylesheet rules that set text colour together with a solid background', () => {
  it('all meet WCAG AA (>= 4.5:1)', () => {
    const failing: string[] = [];
    const checked: string[] = [];
    for (const block of css.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
      const selector = block[1].trim().replace(/\s+/g, ' ');
      // the body is prefixed so that the first declaration is matched like the others
      const body = `;${block[2]}`;
      const colour = body.match(/;\s*color:\s*([^;]+);/)?.[1];
      const background = body.match(/;\s*background:\s*([^;]+);/)?.[1];
      if (!colour || !background) continue;
      const fg = resolve(colour);
      const bgs = resolve(background);
      if (!fg || !bgs) continue; // gradients, images, inherited colours: covered by the pairs above
      const ratio = contrastRatio(fg, bgs);
      checked.push(selector);
      if (ratio < 4.5) failing.push(`${selector} ${fg} on ${bgs} = ${ratio.toFixed(2)}:1`);
    }
    expect(checked.length).toBeGreaterThan(10);
    expect(failing, failing.join('\n')).toEqual([]);
  });
});
