/** WCAG 2.x contrast helpers (used by tests and by the colour pickers on the heat map). */

export function hexToRgb(hex: string): [number, number, number] {
  const h = hex.replace('#', '');
  const n =
    h.length === 3
      ? h.split('').map((c) => parseInt(c + c, 16))
      : [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16));
  return n as [number, number, number];
}

export function luminance(hex: string): number {
  const [r, g, b] = hexToRgb(hex).map((c) => {
    const s = c / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

export function contrastRatio(fg: string, bg: string): number {
  const [l1, l2] = [luminance(fg), luminance(bg)];
  return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
}

/** Choose the text colour that meets AA (>= 4.5:1) on the given background, preferring light text on dark fills. */
export function textOn(background: string, light = '#ffffff', dark = '#03102b'): string {
  return contrastRatio(light, background) >= contrastRatio(dark, background) ? light : dark;
}
