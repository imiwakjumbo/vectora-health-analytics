/** Formatting helpers: explicit, Intl-free implementations so output is identical in every
 * runtime (including headless browsers with a reduced ICU). en-GB conventions: ',' for
 * thousands, '.' for decimals, no currency or compact notation except where stated. */

function group(intPart: string): string {
  const negative = intPart.startsWith('-');
  const digits = negative ? intPart.slice(1) : intPart;
  const grouped = digits.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  return negative ? `-${grouped}` : grouped;
}

/** Fixed number of decimals (default 0), thousands separators, '-' for missing. */
export function formatNumber(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '–';
  if (!Number.isFinite(value)) return String(value);
  const fixed = Math.abs(value) >= 1e21 ? value.toExponential(2) : value.toFixed(digits);
  const [intPart, frac] = fixed.split('.');
  return frac ? `${group(intPart)}.${frac}` : group(intPart);
}

/** Round to `significant` significant digits (default 3) with thousands separators. */
export function significant(value: number, significant = 3): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '–';
  if (value === 0) return '0';
  if (!Number.isFinite(value)) return String(value);
  const magnitude = Math.floor(Math.log10(Math.abs(value)));
  const factor = 10 ** (magnitude - significant + 1);
  const decimals = Math.max(0, significant - 1 - magnitude);
  const rounded = Math.round(value / factor) * factor;
  const fixed = rounded.toFixed(Math.min(decimals, 20));
  const [intPart, frac = ''] = fixed.split('.');
  const trimmed = frac.replace(/0+$/, '');
  return trimmed ? `${group(intPart)}.${trimmed}` : group(intPart);
}

/** Values for very small numbers (e.g. p-values, rates per 100,000) with 3 significant digits. */
export function formatDecimal(value: number | null | undefined, sig = 3): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '–';
  const abs = Math.abs(value);
  if (abs !== 0 && abs < 0.001) {
    // keep small p-values and fine rates readable: up to 6 significant digits
    return significant(value, sig + 3);
  }
  if (abs >= 100 && abs < 1e6 && Number.isInteger(value)) return formatNumber(value);
  return significant(value, sig);
}

export function formatPct(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '–';
  return `${formatNumber(value, digits)}%`;
}

export function formatSigned(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '–';
  if (value === 0) return '0';
  return value > 0 ? `+${formatNumber(value, digits)}` : formatNumber(value, digits);
}

export function formatP(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '–';
  if (value === 0) return '0';
  if (value < 0.001) return '< 0.001';
  return significant(value, 3);
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

function parse(iso: string): Date | null {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? null : d;
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '–';
  const d = parse(iso);
  if (!d) return iso;
  const hh = String(d.getUTCHours()).padStart(2, '0');
  const mm = String(d.getUTCMinutes()).padStart(2, '0');
  return `${formatDate(iso)}, ${hh}:${mm} UTC`;
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return '–';
  const d = parse(iso);
  if (!d) return iso;
  return `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}`;
}

export function shortSha(sha: string | null | undefined): string {
  return sha ? `${sha.slice(0, 12)}…` : '–';
}

export function periodLabel(start: number, end: number, range: number): string {
  if (range === 1) return String(start);
  return `${start}–${end}`;
}

export const STATUS_LABEL: Record<string, string> = {
  observed: 'Observed',
  missing: 'Missing',
  suppressed: 'Suppressed',
  not_published: 'Not published',
  promoted: 'Promoted',
  rejected: 'Rejected',
  ineligible: 'Ineligible',
  succeeded: 'Succeeded',
  partial: 'Partial',
  failed: 'Failed',
  ok: 'OK',
  degraded: 'Degraded',
  info: 'Info',
  warning: 'Warning',
  error: 'Error',
  running: 'Running',
  terminated: 'Terminated',
  current: 'Current',
};

export function statusLabel(status: string | null | undefined): string {
  if (!status) return '–';
  return STATUS_LABEL[status] ?? status.replaceAll('_', ' ');
}

export const NATION_LABEL: Record<string, string> = {
  E92000001: 'England',
  W92000004: 'Wales',
  S92000003: 'Scotland',
  N92000002: 'Northern Ireland',
  K02000001: 'United Kingdom',
};

export const SOURCE_LABEL: Record<string, string> = {
  OHID_FINGERTIPS: 'OHID Fingertips (PHOF)',
  ONS_MYE: 'ONS mid-year population estimates',
  ONS_GEOGRAPHY: 'ONS Open Geography',
  PHS_SCOT: 'NHS Scotland open data',
  STATSWALES: 'StatsWales',
  WB_WDI: 'World Bank WDI',
};

export function titleCaseSlug(slug: string): string {
  return slug
    .split(/[-_]/)
    .map((w) => (w ? w[0].toUpperCase() + w.slice(1) : w))
    .join(' ');
}

/** Axis tick: at most one decimal, thousands separators, compact for millions. */
export function formatAxis(value: number): string {
  if (Math.abs(value) >= 1e6) return `${significant(value / 1e6, 3)}M`;
  return formatNumber(value, Number.isInteger(value) ? 0 : 1);
}

/** Values on screen: one decimal for rates and percentages, significant digits otherwise. */
export function formatValue(
  value: number | null | undefined,
  unit?: string | null,
  digits?: number,
): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '–';
  const d =
    digits ??
    (unit && (unit.startsWith('%') || unit.startsWith('per ') || unit.startsWith('Years'))
      ? 1
      : undefined);
  return d === undefined ? formatDecimal(value) : formatNumber(value, d);
}
