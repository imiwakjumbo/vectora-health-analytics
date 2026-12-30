import { describe, expect, it } from 'vitest';
import {
  formatAxis,
  formatDateTime,
  formatDecimal,
  formatNumber,
  formatP,
  formatSigned,
  formatValue,
  significant,
} from './format';

describe('Intl-free number formatting (en-GB conventions)', () => {
  it('groups thousands and never depends on the runtime locale', () => {
    expect(formatNumber(171028)).toBe('171,028');
    expect(formatNumber(2400)).toBe('2,400');
    expect(formatNumber(999)).toBe('999');
    expect(formatNumber(1000)).toBe('1,000');
    expect(formatNumber(-1234567)).toBe('-1,234,567');
    expect(formatNumber(12.345, 2)).toBe('12.35');
    expect(formatNumber(null)).toBe('–');
    expect(formatNumber(Number.NaN)).toBe('–');
  });

  it('rounds to significant digits without pretending precision', () => {
    expect(significant(78.8063)).toBe('78.8');
    expect(significant(0.5703)).toBe('0.57');
    expect(significant(-6.87)).toBe('-6.87');
    expect(significant(1541334.6)).toBe('1,540,000');
    expect(significant(0)).toBe('0');
    expect(significant(100)).toBe('100');
    expect(formatDecimal(79.6)).toBe('79.6');
    expect(formatDecimal(0.000123456)).toBe('0.000123456');
    expect(formatDecimal(7)).toBe('7');
  });

  it('formats signs, percentages and p-values explicitly', () => {
    expect(formatSigned(2.641, 1)).toBe('+2.6');
    expect(formatSigned(-6.87, 1)).toBe('-6.9');
    expect(formatSigned(0, 1)).toBe('0');
    expect(formatP(0)).toBe('0');
    expect(formatP(3.97e-24)).toBe('< 0.001');
    expect(formatP(0.0123)).toBe('0.0123');
  });

  it('uses unit-aware decimals for values and compact axis ticks', () => {
    expect(formatValue(70.4, '%')).toBe('70.4');
    expect(formatValue(2.641, 'Years')).toBe('2.6');
    expect(formatValue(1234.5, 'count')).toBe('1,230'); // 3 significant digits
    expect(formatValue(null, '%')).toBe('–');
    expect(formatAxis(79.6)).toBe('79.6');
    expect(formatAxis(80)).toBe('80');
    expect(formatAxis(1541334.6)).toBe('1.54M');
  });

  it('formats ISO timestamps in UTC with en-GB date order', () => {
    expect(formatDateTime('2026-12-30T22:15:28.338645+08:00')).toBe('30 Dec 2026, 14:15 UTC');
    expect(formatDateTime('2026-01-05T09:00:00Z')).toBe('5 Jan 2026, 09:00 UTC');
    expect(formatDateTime(null)).toBe('–');
  });
});
