/** Colour-blind-safe categorical palette (Okabe & Ito 2008) and status colours. */
export const SERIES = [
  '#0072b2',
  '#e69f00',
  '#009e73',
  '#cc79a7',
  '#56b4e9',
  '#d55e00',
  '#6b7f99',
  '#000000',
];

export const STATUS_COLOUR: Record<string, string> = {
  observed: '#0072b2',
  missing: '#d55e00',
  suppressed: '#e69f00',
  not_published: '#cfcfcf',
};

export const STATUS_PATTERN: Record<string, string> = {
  // text alternatives / markers so colour is never the only carrier of meaning
  observed: '',
  missing: '×',
  suppressed: 'half',
  not_published: '·',
};

export function seriesColour(i: number): string {
  return SERIES[i % SERIES.length];
}

/** Hex grid line colour from the global tokens (kept in sync with :root --border). */
export const GRID = '#e2dcd2';
export const AXIS = '#6b7f99';
export const NAVY = '#0b2a4a';
export const NAVY_MIDNIGHT = '#03102b';
