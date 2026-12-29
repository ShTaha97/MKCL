// Golden tests for the sieve sheet: D10/D30/D60 by log interpolation, Cu, Cc, fractions, USCS,
// and the chart's log scale. The sample is made up.
import { describe, expect, it } from 'vitest';

import { chartX, chartY, CHART, dAt, fixed, MINORS, points, sieveCalc, SIEVE_SET } from './sieve';

const PASSING = [100, 100, 100, 100, 97, 85, 70, 55, 42, 30, 20, 12, 8];
const pass = Object.fromEntries(SIEVE_SET.map(({ mm }, i) => [String(mm), String(PASSING[i])]));

describe('sieve calculation', () => {
  it('works the made-up example', () => {
    const r = sieveCalc({ pass, ll: '30', pl: '22' });
    expect(r.D10).toBeCloseTo(0.1061, 4);
    expect(r.D30).toBeCloseTo(0.425, 6);
    expect(r.D60).toBeCloseTo(2.668, 3);
    expect(fixed(r.Cu, 2)).toBe('25.16');
    expect(fixed(r.Cc, 2)).toBe('0.64');
    expect(fixed(r.Cc, 3)).toBe('0.638');
    expect(r.gravel).toBe(30);
    expect(r.sand).toBe(62);
    expect(r.fines).toBe(8);
    expect(r.uscs?.symbol).toBe('SP-SC');
    expect(r.uscs?.name.ar).toBe('رمل رديء التدرّج مع طين مع حصى');
  });

  it('shows no class until the classifier has enough', () => {
    // No LL/PL: a dual class needs them.
    expect(sieveCalc({ pass, ll: '', pl: '' }).uscs).toBeNull();
    const empty = sieveCalc({ pass: {}, ll: '', pl: '' });
    expect(empty).toEqual({
      D10: null,
      D30: null,
      D60: null,
      Cu: null,
      Cc: null,
      fines: null,
      gravel: null,
      sand: null,
      uscs: null,
    });
  });

  it('skips sieves with nothing typed', () => {
    expect(points({ '4.75': '70', '0.075': '', '2': 'x' })).toEqual([{ mm: 4.75, p: 70 }]);
  });

  it('interpolates on a log scale, never extrapolates, and takes a flat bracket', () => {
    const pts = [
      { mm: 1, p: 10 },
      { mm: 100, p: 90 },
    ];
    expect(dAt(pts, 50)).toBeCloseTo(10, 9);
    expect(dAt(pts, 5)).toBeNull();
    expect(dAt(pts, 95)).toBeNull();
    expect(
      dAt(
        [
          { mm: 2, p: 30 },
          { mm: 4, p: 30 },
        ],
        30,
      ),
    ).toBe(2);
  });

  it('takes the first bracket from the fine end', () => {
    const pts = [
      { mm: 0.1, p: 5 },
      { mm: 1, p: 20 },
      { mm: 10, p: 5 },
      { mm: 100, p: 20 },
    ];
    expect(dAt(pts, 10)).toBeLessThan(1);
  });

  it('formats empty values as a dash', () => {
    expect(fixed(null, 3)).toBe('—');
    expect(fixed(0.10612, 3)).toBe('0.106');
  });
});

describe('grading chart scale', () => {
  it('puts 100 mm at the left edge and 0.001 mm at the right', () => {
    expect(chartX(100)).toBe(CHART.left);
    expect(chartX(0.001)).toBeCloseTo(CHART.width - CHART.right, 9);
    expect(chartX(1)).toBeCloseTo(CHART.left + (2 / 5) * (CHART.width - CHART.left - CHART.right));
  });

  it('puts 100 % at the top and 0 % at the bottom', () => {
    expect(chartY(100)).toBe(CHART.top);
    expect(chartY(0)).toBe(CHART.height - CHART.bottom);
  });

  it('draws minor lines 2–9 × each decade', () => {
    expect(MINORS).toHaveLength(40);
    expect(MINORS).toContain(20);
    expect(MINORS).toContain(0.002);
  });
});
