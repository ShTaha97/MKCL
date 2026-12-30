// Golden tests for the USCS port: every branch of the old `uscsClassify`, with made-up inputs.
import { describe, expect, it } from 'vitest';

import ar from '@/i18n/locales/ar.json';

import { fractions, num, uscsClassify, type UscsInput } from './uscs';

function ok(input: UscsInput) {
  const result = uscsClassify(input);
  if (!result.ok) throw new Error(`expected a class, got ${result.error}`);
  return result;
}

function error(input: UscsInput) {
  const result = uscsClassify(input);
  if (result.ok) throw new Error(`expected an error, got ${result.symbol}`);
  return result.error;
}

describe('num', () => {
  it('reads typed values as the old num()', () => {
    expect(num('')).toBeNull();
    expect(num(null)).toBeNull();
    expect(num(undefined)).toBeNull();
    expect(num('abc')).toBeNull();
    expect(num('12.5')).toBe(12.5);
    expect(num(0)).toBe(0);
  });
});

describe('uscsClassify: missing input', () => {
  it.each([
    [{}, 'needP200'],
    [{ p200: 60 }, 'needLimitsFine'],
    [{ p200: 60, LL: 40 }, 'needLimitsFine'],
    [{ p200: 30 }, 'needP4'],
    [{ p200: 3, p4: 40 }, 'needCuCcClean'],
    [{ p200: 3, p4: 40, Cu: 5 }, 'needCuCcClean'],
    [{ p200: 20, p4: 50 }, 'needLimitsCoarse'],
    [{ p200: 8, p4: 70, LL: 30, PL: 22 }, 'needCuCcDual'],
    [{ p200: 8, p4: 70, Cu: 25, Cc: 0.6 }, 'needLimitsDual'],
  ] as const)('%o → %s', (input, code) => {
    expect(error(input)).toBe(code);
  });

  it('keeps the old Arabic messages word for word', () => {
    expect(ar.geo.uscs.errors).toEqual({
      needP200: 'أدخل نسبة المار من منخل 200 على الأقل',
      needLimitsFine: 'أدخل حدّي السيولة واللدونة (LL/PL) لتصنيف الناعم',
      needP4: 'أدخل نسبة المار من منخل 4 لتحديد حصى/رمل',
      needCuCcClean: 'أدخل Cu و Cc لتصنيف المادة النظيفة',
      needLimitsCoarse: 'أدخل LL/PL لتصنيف الطبقة الدقيقة',
      needCuCcDual: 'أدخل Cu و Cc (ومع LL/PL) للتصنيف المزدوج',
      needLimitsDual: 'أدخل LL/PL للتصنيف المزدوج',
    });
  });
});

describe('uscsClassify: fine-grained (fines ≥ 50)', () => {
  it('example A: sandy lean clay', () => {
    const r = ok({ p200: 65, p4: 95, LL: 45, PL: 20 });
    expect(r.symbol).toBe('CL');
    expect(r.PI).toBe(25);
    expect(r.name).toEqual({
      ar: 'طين قليل اللدونة (طين هزيل) رملي',
      en: 'Sandy lean clay',
    });
  });

  it.each([
    [
      { p200: 80, p4: 100, LL: 60, PL: 30, organic: true },
      'OH',
      'طين/سلت عضوي عالي اللدونة مع رمل',
    ],
    [{ p200: 90, p4: 90, LL: 30, PL: 20, organic: true }, 'OL', 'طين/سلت عضوي قليل اللدونة'],
    [{ p200: 100, LL: 60, PL: 20 }, 'CH', 'طين عالي اللدونة (طين دسم)'],
    [{ p200: 100, LL: 60, PL: 50 }, 'MH', 'سلت مرن'],
    [{ p200: 100, LL: 30, PL: 28 }, 'ML', 'سلت'],
    [{ p200: 100, LL: 25, PL: 19 }, 'CL-ML', 'طين سلتي'],
    [{ p200: 60, p4: 60, LL: 45, PL: 20 }, 'CL', 'طين قليل اللدونة (طين هزيل) حصوي'],
    [{ p200: 80, p4: 85, LL: 45, PL: 20 }, 'CL', 'طين قليل اللدونة (طين هزيل) مع حصى'],
    [{ p200: 80, p4: 100, LL: 45, PL: 20 }, 'CL', 'طين قليل اللدونة (طين هزيل) مع رمل'],
  ] as const)('%o → %s', (input, symbol, name) => {
    const r = ok(input);
    expect(r.symbol).toBe(symbol);
    expect(r.name.ar).toBe(name);
  });

  it('names the modifiers in English too', () => {
    expect(ok({ p200: 60, p4: 60, LL: 45, PL: 20 }).name.en).toBe('Gravelly lean clay');
    expect(ok({ p200: 80, p4: 85, LL: 45, PL: 20 }).name.en).toBe('Lean clay with gravel');
  });
});

describe('uscsClassify: coarse-grained (fines < 50)', () => {
  it('example B: dual SP-SC with gravel', () => {
    const r = ok({ p200: 8, p4: 70, Cu: 25.16, Cc: 0.638, LL: 30, PL: 22 });
    expect(r.symbol).toBe('SP-SC');
    expect(r.PI).toBe(8);
    expect(r.name).toEqual({
      ar: 'رمل رديء التدرّج مع طين مع حصى',
      en: 'Poorly graded sand with clay and gravel',
    });
  });

  it('example C: well-graded gravel with sand', () => {
    const r = ok({ p200: 3, p4: 40, Cu: 5, Cc: 2 });
    expect(r.symbol).toBe('GW');
    expect(r.PI).toBeNull();
    expect(r.name).toEqual({ ar: 'حصى جيد التدرّج مع رمل', en: 'Well-graded gravel with sand' });
  });

  it.each([
    [{ p200: 3, p4: 40, Cu: 3, Cc: 2 }, 'GP', 'حصى رديء التدرّج مع رمل'],
    [{ p200: 2, p4: 95, Cu: 7, Cc: 1.5 }, 'SW', 'رمل جيد التدرّج'],
    [{ p200: 2, p4: 95, Cu: 5, Cc: 1.5 }, 'SP', 'رمل رديء التدرّج'],
    [{ p200: 2, p4: 95, Cu: 7, Cc: 3.5 }, 'SP', 'رمل رديء التدرّج'],
    [{ p200: 20, p4: 30, LL: 40, PL: 20 }, 'GC', 'حصى طيني'],
    [{ p200: 20, p4: 30, LL: 40, PL: 35 }, 'GM', 'حصى سلتي'],
    [{ p200: 20, p4: 30, LL: 25, PL: 19 }, 'GC-GM', 'حصى طيني سلتي'],
    [{ p200: 20, p4: 90, LL: 40, PL: 20 }, 'SC', 'رمل طيني'],
    [{ p200: 20, p4: 90, LL: 40, PL: 35 }, 'SM', 'رمل سلتي'],
    [{ p200: 20, p4: 90, LL: 25, PL: 19 }, 'SC-SM', 'رمل طيني سلتي'],
    // Organic fines in a coarse soil fall to M, as coded.
    [{ p200: 20, p4: 90, LL: 40, PL: 20, organic: true }, 'SM', 'رمل سلتي'],
    [{ p200: 10, p4: 30, Cu: 10, Cc: 2, LL: 30, PL: 28 }, 'GW-GM', 'حصى جيد التدرّج مع سلت مع رمل'],
    [{ p200: 10, p4: 90, Cu: 10, Cc: 2, LL: 25, PL: 19 }, 'SW-SC', 'رمل جيد التدرّج مع طين'],
    // A tie between gravel and sand is sand.
    [{ p200: 2, p4: 51, Cu: 7, Cc: 2 }, 'SW', 'رمل جيد التدرّج مع حصى'],
  ] as const)('%o → %s', (input, symbol, name) => {
    const r = ok(input);
    expect(r.symbol).toBe(symbol);
    expect(r.name.ar).toBe(name);
  });

  it('accepts typed text', () => {
    expect(ok({ p200: '3', p4: '40', Cu: '5', Cc: '2' }).symbol).toBe('GW');
  });
});

describe('fractions', () => {
  it('rounds to whole numbers and never goes below 0', () => {
    expect(fractions(95, 65)).toEqual({ gravel: '5', sand: '30', fines: '65' });
    expect(fractions(50, 60)).toEqual({ gravel: '50', sand: '0', fines: '60' });
    expect(fractions('', 20)).toBeNull();
  });
});
