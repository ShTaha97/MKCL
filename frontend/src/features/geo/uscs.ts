// USCS classification (ASTM D2487), a 1:1 port of the old `uscsClassify` (lab.js, doc70
// formulas). The old gaps are kept as coded: no U-line, no peat, organic is a checkbox.
// The Arabic names are the old ones word for word; the English names follow the same rules.

/** A value typed into a form: empty, a number, or text that may hold one. */
export type Entry = string | number | null | undefined;

export interface UscsInput {
  p4?: Entry;
  p200?: Entry;
  LL?: Entry;
  PL?: Entry;
  Cu?: Entry;
  Cc?: Entry;
  organic?: boolean;
}

export interface Bilingual {
  ar: string;
  en: string;
}

/** Why a classification needs more input; each has its old Arabic message in `geo.uscs.errors`. */
export type UscsError =
  | 'needP200'
  | 'needLimitsFine'
  | 'needP4'
  | 'needCuCcClean'
  | 'needLimitsCoarse'
  | 'needCuCcDual'
  | 'needLimitsDual';

export type UscsResult =
  | { ok: true; symbol: string; name: Bilingual; PI: number | null }
  | { ok: false; error: UscsError };

/** '' / null / not a number → null, as the old `num`. */
export function num(value: Entry): number | null {
  if (value === '' || value === null || value === undefined) return null;
  const n = Number(value);
  return Number.isNaN(n) ? null : n;
}

/** Rounded to one decimal, as `+(x).toFixed(1)`. */
function round1(value: number): number {
  return Number(value.toFixed(1));
}

type FinesSymbol = 'O' | 'C' | 'M' | 'CM';

function lower(text: string): string {
  return text.charAt(0).toLowerCase() + text.slice(1);
}

/** English " with x", or " and x" once the name already has a "with". */
function withEn(name: string, what: string): string {
  return `${name}${name.includes(' with ') ? ' and' : ' with'} ${what}`;
}

export function uscsClassify(input: UscsInput): UscsResult {
  const p200 = num(input.p200);
  const p4 = num(input.p4);
  const LL = num(input.LL);
  const PL = num(input.PL);
  const Cu = num(input.Cu);
  const Cc = num(input.Cc);
  const organic = Boolean(input.organic);

  if (p200 === null) return { ok: false, error: 'needP200' };
  const PI = LL !== null && PL !== null ? round1(LL - PL) : null;
  const Aline = LL !== null ? 0.73 * (LL - 20) : null;
  const fines = p200;
  const coarse = 100 - p200;
  const gravel = p4 !== null ? 100 - p4 : null;
  const sand = p4 !== null ? p4 - p200 : null;

  const finesSym = (): FinesSymbol | null => {
    if (PI === null || LL === null || Aline === null) return null;
    if (organic) return 'O';
    if (PI > 7 && PI >= Aline) return 'C';
    if (PI < 4 || PI < Aline) return 'M';
    if (PI >= 4 && PI <= 7 && PI >= Aline) return 'CM';
    return 'M';
  };

  if (fines >= 50) {
    if (PI === null || LL === null || Aline === null) return { ok: false, error: 'needLimitsFine' };
    const H = LL >= 50;
    let symbol: string;
    let ar: string;
    let en: string;
    if (organic) {
      symbol = H ? 'OH' : 'OL';
      ar = H ? 'طين/سلت عضوي عالي اللدونة' : 'طين/سلت عضوي قليل اللدونة';
      en = H ? 'Organic clay/silt, high plasticity' : 'Organic clay/silt, low plasticity';
    } else if (H) {
      if (PI >= Aline) {
        symbol = 'CH';
        ar = 'طين عالي اللدونة (طين دسم)';
        en = 'Fat clay';
      } else {
        symbol = 'MH';
        ar = 'سلت مرن';
        en = 'Elastic silt';
      }
    } else if (PI > 7 && PI >= Aline) {
      symbol = 'CL';
      ar = 'طين قليل اللدونة (طين هزيل)';
      en = 'Lean clay';
    } else if (PI < 4 || PI < Aline) {
      symbol = 'ML';
      ar = 'سلت';
      en = 'Silt';
    } else {
      symbol = 'CL-ML';
      ar = 'طين سلتي';
      en = 'Silty clay';
    }
    const g = gravel ?? 0;
    const s = sand ?? 0;
    if (coarse >= 15) {
      const sandy = s >= g;
      if (coarse >= 30) {
        ar += sandy ? ' رملي' : ' حصوي';
        en = `${sandy ? 'Sandy' : 'Gravelly'} ${lower(en)}`;
      } else {
        ar += sandy ? ' مع رمل' : ' مع حصى';
        en = withEn(en, sandy ? 'sand' : 'gravel');
      }
    }
    return { ok: true, symbol, name: { ar, en }, PI };
  }

  if (p4 === null || gravel === null || sand === null) return { ok: false, error: 'needP4' };
  const isGravel = gravel > sand;
  const G = isGravel ? 'G' : 'S';
  const baseAr = isGravel ? 'حصى' : 'رمل';
  const baseEn = isGravel ? 'gravel' : 'sand';
  const grade = (): 'W' | 'P' | null => {
    if (Cu === null || Cc === null) return null;
    const well = isGravel ? Cu >= 4 && Cc >= 1 && Cc <= 3 : Cu >= 6 && Cc >= 1 && Cc <= 3;
    return well ? 'W' : 'P';
  };
  const gradeAr = (g: 'W' | 'P') => (g === 'W' ? ' جيد التدرّج' : ' رديء التدرّج');
  const gradeEn = (g: 'W' | 'P') => (g === 'W' ? 'Well-graded' : 'Poorly graded');

  let symbol: string;
  let ar: string;
  let en: string;
  if (fines < 5) {
    const g = grade();
    if (g === null) return { ok: false, error: 'needCuCcClean' };
    symbol = G + g;
    ar = baseAr + gradeAr(g);
    en = `${gradeEn(g)} ${baseEn}`;
  } else if (fines > 12) {
    const fs = finesSym();
    if (fs === null) return { ok: false, error: 'needLimitsCoarse' };
    if (fs === 'CM') {
      symbol = `${G}C-${G}M`;
      ar = `${baseAr} طيني سلتي`;
      en = `Silty, clayey ${baseEn}`;
    } else if (fs === 'C') {
      symbol = `${G}C`;
      ar = `${baseAr} طيني`;
      en = `Clayey ${baseEn}`;
    } else {
      symbol = `${G}M`;
      ar = `${baseAr} سلتي`;
      en = `Silty ${baseEn}`;
    }
  } else {
    const g = grade();
    const fs = finesSym();
    if (g === null) return { ok: false, error: 'needCuCcDual' };
    if (fs === null) return { ok: false, error: 'needLimitsDual' };
    const f = fs === 'C' || fs === 'CM' ? 'C' : 'M';
    symbol = `${G}${g}-${G}${f}`;
    ar = baseAr + gradeAr(g) + (f === 'C' ? ' مع طين' : ' مع سلت');
    en = `${gradeEn(g)} ${baseEn} with ${f === 'C' ? 'clay' : 'silt'}`;
  }
  const other = isGravel ? sand || 0 : gravel || 0;
  if (other >= 15) {
    ar += isGravel ? ' مع رمل' : ' مع حصى';
    en = withEn(en, isGravel ? 'sand' : 'gravel');
  }
  return { ok: true, symbol, name: { ar, en }, PI };
}

/** Gravel / sand / fines as the classifier screen shows them: whole numbers, never below 0. */
export function fractions(p4: Entry, p200: Entry) {
  const four = num(p4);
  const fine = num(p200);
  if (four === null || fine === null) return null;
  return {
    gravel: Math.max(0, 100 - four).toFixed(0),
    sand: Math.max(0, four - fine).toFixed(0),
    fines: fine.toFixed(0),
  };
}
