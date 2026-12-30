// Sieve analysis (lab.js SIEVE_SET / sieveD / sieveCalc / sieveChart; doc70 formulas): the
// input is % passing per sieve, D10/D30/D60 by log interpolation (no extrapolation), Cu, Cc,
// the fractions and the USCS class.
import { num, uscsClassify, type Entry, type UscsResult } from './uscs';

/** The 13 sieves, coarse to fine: size in mm and the label printed on the sheet. */
export const SIEVE_SET = [
  { mm: 75, label: '3"' },
  { mm: 50, label: '2"' },
  { mm: 37.5, label: '1½"' },
  { mm: 25, label: '1"' },
  { mm: 19, label: '¾"' },
  { mm: 9.5, label: '⅜"' },
  { mm: 4.75, label: '#4' },
  { mm: 2, label: '#10' },
  { mm: 0.85, label: '#20' },
  { mm: 0.425, label: '#40' },
  { mm: 0.25, label: '#60' },
  { mm: 0.15, label: '#100' },
  { mm: 0.075, label: '#200' },
] as const;

/** % passing typed per sieve, keyed by the size in mm as text ("4.75"). */
export type Passing = Partial<Record<string, string>>;

export interface Point {
  mm: number;
  p: number;
}

/** The sieves with a number typed, coarse to fine. */
export function points(pass: Passing): Point[] {
  return SIEVE_SET.flatMap(({ mm }) => {
    const p = num(pass[String(mm)]);
    return p === null || !Number.isFinite(p) ? [] : [{ mm, p }];
  });
}

/** The size at which `target` % passes; the first bracket from the fine end wins. */
export function dAt(pts: readonly Point[], target: number): number | null {
  const sorted = [...pts].sort((a, b) => a.mm - b.mm);
  for (let i = 0; i < sorted.length - 1; i += 1) {
    const a = sorted[i];
    const b = sorted[i + 1];
    if (!a || !b) continue;
    if ((a.p <= target && b.p >= target) || (a.p >= target && b.p <= target)) {
      if (b.p === a.p) return a.mm;
      const t = (target - a.p) / (b.p - a.p);
      return 10 ** (Math.log10(a.mm) + t * (Math.log10(b.mm) - Math.log10(a.mm)));
    }
  }
  return null;
}

export interface SieveInput {
  pass: Passing;
  ll: Entry;
  pl: Entry;
}

export interface SieveResult {
  D10: number | null;
  D30: number | null;
  D60: number | null;
  Cu: number | null;
  Cc: number | null;
  fines: number | null;
  gravel: number | null;
  sand: number | null;
  /** Shown only when the classifier succeeds. */
  uscs: Extract<UscsResult, { ok: true }> | null;
}

export function sieveCalc({ pass, ll, pl }: SieveInput): SieveResult {
  const pts = points(pass);
  const p4 = num(pass['4.75']);
  const p200 = num(pass['0.075']);
  const D10 = dAt(pts, 10);
  const D30 = dAt(pts, 30);
  const D60 = dAt(pts, 60);
  const Cu = D10 && D60 ? D60 / D10 : null;
  const Cc = D10 && D30 && D60 ? (D30 * D30) / (D10 * D60) : null;
  const fines = p200;
  const gravel = p4 !== null ? 100 - p4 : null;
  const sand = p4 !== null && fines !== null ? p4 - fines : null;
  let uscs: SieveResult['uscs'] = null;
  if (p4 !== null && p200 !== null) {
    const result = uscsClassify({ p4, p200, LL: ll, PL: pl, Cu, Cc });
    if (result.ok) uscs = result;
  }
  return { D10, D30, D60, Cu, Cc, fines, gravel, sand, uscs };
}

/** A value to `digits` decimals, or «—». */
export function fixed(value: number | null, digits: number): string {
  return value === null ? '—' : value.toFixed(digits);
}

/** The grading chart's frame: log x from 100 mm (left) to 0.001 mm (right), y 0–100 %. */
export const CHART = { width: 680, height: 340, left: 52, right: 14, top: 14, bottom: 38 } as const;
const X_MAX = 100;
const X_MIN = 0.001;
const SPAN = Math.log10(X_MAX) - Math.log10(X_MIN);

export function chartX(mm: number, width: number = CHART.width): number {
  const plot = width - CHART.left - CHART.right;
  return CHART.left + ((Math.log10(X_MAX) - Math.log10(mm)) / SPAN) * plot;
}

export function chartY(p: number, height: number = CHART.height): number {
  const plot = height - CHART.top - CHART.bottom;
  return CHART.top + ((100 - p) / 100) * plot;
}

/** Decades on the x axis, and the minor lines 2–9 × each decade inside the range. */
export const DECADES = [100, 10, 1, 0.1, 0.01, 0.001] as const;
export const MINORS: readonly number[] = DECADES.slice(1).flatMap((decade) =>
  [2, 3, 4, 5, 6, 7, 8, 9].map((k) => Number((decade * k).toPrecision(6))),
);
