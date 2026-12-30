// Helpers shared by the level-receipt screens «استلام المناسيب» (Phase 8, D-143).
import { useQueryClient, type Query } from '@tanstack/react-query';
import { useCallback } from 'react';
import { useTranslation } from 'react-i18next';

import type {
  BaseEnum,
  BottomEnum,
  ComparisonEnum,
  DecisionEnum,
  Receipt,
  ReceiptPhotoSlotEnum,
  StreetEnum,
} from '@/api/generated/model';
import { ApiError } from '@/api/http';
import { formatDate } from '@/i18n/format';

export const RECEIPT_ROUTES = {
  list: '/receipts',
  new: '/receipts/new',
  board: '/receipts/board',
  mine: '/receipts/mine',
  final: '/receipts/final',
  past: '/receipts/past',
} as const;

/** The permission codes of the receipts screens (D-143 #3). */
export const VIEW = 'lab.receipts.view';
export const REGISTER = 'lab.receipts.register';
export const MANAGE = 'lab.receipts.manage';
export const PERFORM = 'lab.receipts.perform';
export const FINAL = 'lab.final_approve';
export const MONEY = 'lab.money.view';
export const FINANCE = 'lab.finance.manage';
/** Anyone of these reads every request; a technician reads only their own. */
export const READERS = [VIEW, REGISTER, MANAGE, FINAL] as const;
export const PAST_READERS = [REGISTER, MANAGE, FINAL] as const;

export function receiptPath(id: number): string {
  return `${RECEIPT_ROUTES.list}/${String(id)}`;
}

export function letterPath(id: number): string {
  return `${receiptPath(id)}/letter`;
}

export function visitPath(id: number): string {
  return `${RECEIPT_ROUTES.mine}/${String(id)}`;
}

export const KINDS = ['soil', 'rock', 'pit', 'repl'] as const;
/** The three request buttons (old RQK): a level follows the summary's base. */
export const REQUEST_KINDS = ['level', 'pit', 'repl'] as const;
export const STATES = ['new', 'assigned', 'visited', 'decided', 'approved'] as const;
export const SOURCES = ['project', 'past', 'external', 'manual'] as const;
export const PAY = ['unpaid', 'paid', 'contract'] as const;
export const TITLES = [1, 2, 3] as const;
export const DIRECTIONS = ['N', 'S', 'E', 'W'] as const satisfies readonly StreetEnum[];
export const BOTTOMS = [
  'natural',
  'rock',
  'fill',
  'debris',
  'water',
] as const satisfies readonly BottomEnum[];
export const BASES = ['soil', 'rock'] as const satisfies readonly BaseEnum[];
/** The 8 photos: the ground, then the staff «المتر», in each direction. */
export const PHOTO_SLOTS = [
  'g_N',
  'g_S',
  'g_E',
  'g_W',
  'm_N',
  'm_S',
  'm_E',
  'm_W',
] as const satisfies readonly ReceiptPhotoSlotEnum[];

/** The old system's spread limit (`receipts.max_spread_m`); the server judges with its setting. */
export const MAX_SPREAD_M = 0.1;

/** The visit as the detail serializer sends it (the schema leaves it untyped). */
export interface VisitInfo {
  reading_n: string;
  reading_s: string;
  reading_e: string;
  reading_w: string;
  pit_level: string | null;
  level: string;
  after: string | null;
  spread: string;
  street: StreetEnum;
  street_label: string;
  bottom: BottomEnum;
  bottom_label: string;
  note: string;
  by_name: string;
  at: string;
}

export interface ReceiptEvent {
  id: number;
  text: string;
  actor_name: string;
  at: string;
}

export function visitOf(value: unknown): VisitInfo | null {
  return value ? (value as VisitInfo) : null;
}

export function eventsOf(list: readonly unknown[] | undefined): ReceiptEvent[] {
  return (list ?? []) as ReceiptEvent[];
}

function round2(value: number): number {
  return Math.round(value * 100) / 100;
}

/** A number typed in either digit set, or null when empty or not a number. */
export function toNumber(text: string): number | null {
  const latin = text
    .trim()
    .replace(/[٠-٩]/g, (digit) => String(digit.charCodeAt(0) - 0x660))
    .replace(/[۰-۹]/g, (digit) => String(digit.charCodeAt(0) - 0x6f0))
    .replace(/[٫,]/, '.');
  if (latin === '') return null;
  const value = Number(latin);
  return Number.isFinite(value) ? value : null;
}

/** avg4 and the spread of the four readings (old rcvVisit), or null until all four are numbers. */
export function averageAndSpread(
  readings: readonly string[],
): { average: number; spread: number } | null {
  const values = readings.map(toNumber);
  if (values.length !== 4 || values.some((value) => value === null || value < 0)) return null;
  const numbers = values as number[];
  const sum = numbers.reduce((total, value) => total + value, 0);
  return {
    average: round2(sum / 4),
    spread: round2(Math.max(...numbers) - Math.min(...numbers)),
  };
}

/** Two decimals, as the letter and the log print them. */
export function n2(value: number | string | null | undefined): string {
  if (value === null || value === undefined || value === '') return '';
  const number = typeof value === 'number' ? value : Number(value);
  return Number.isFinite(number) ? number.toFixed(2) : String(value);
}

/** The decision the comparison points to; another one needs edited wording (D-143 #6). */
export function expectedDecision(comparison: ComparisonEnum | '' | undefined): DecisionEnum {
  return comparison === 'match' || comparison === 'deeper' ? 'no_objection' : 'objection';
}

/** Lines compared the way the server does: trimmed, empty ones dropped. */
export function cleanText(text: string): string {
  return text
    .replace(/\r\n/g, '\n')
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean)
    .join('\n');
}

export function today(now = new Date()): string {
  return formatDate(now);
}

export function addDays(day: string, days: number): string {
  const [year, month, date] = day.split('-').map(Number);
  return formatDate(new Date(year ?? 1970, (month ?? 1) - 1, (date ?? 1) + days));
}

/** rcvDayT: «اليوم», «بكرا», «متأخر — date», else the date. */
export function dayKind(day: string, now: string): 'today' | 'tomorrow' | 'late' | 'later' {
  if (day === now) return 'today';
  if (day === addDays(now, 1)) return 'tomorrow';
  return day < now ? 'late' : 'later';
}

/** Late: still open and its day has passed. */
export function isLate(receipt: Pick<Receipt, 'state' | 'visit_date'>, now: string): boolean {
  return (receipt.state === 'new' || receipt.state === 'assigned') && receipt.visit_date < now;
}

function isReceiptQuery(query: Query): boolean {
  const [first] = query.queryKey;
  return (
    typeof first === 'string' &&
    (first.startsWith('/api/v1/receipts/') || first.startsWith('/api/v1/lab/today/'))
  );
}

/** After an action the receipt screens read again; nothing is polled (D-070). */
export function useRefreshReceipts(): () => Promise<void> {
  const client = useQueryClient();
  return useCallback(() => client.invalidateQueries({ predicate: isReceiptQuery }), [client]);
}

/** Whether the person holds any of these codes. */
export function holdsAny(permissions: readonly string[] | undefined, codes: readonly string[]) {
  return codes.some((code) => permissions?.includes(code) ?? false);
}

/** The server's "required" answer for a field, given before asking it (a blank reason). */
export function requiredError(field: string): ApiError {
  return new ApiError(400, { code: 'invalid', fields: { [field]: [{ code: 'required' }] } });
}

/** The new-request form opened for a soil project and kind (the project page's buttons). */
export function newRequestPath(mg: string, kind: string): string {
  return `${RECEIPT_ROUTES.new}?${new URLSearchParams({ mg, kind }).toString()}`;
}

/**
 * The schema types the comparison and decision as their choices only, but the API sends ''
 * until the visit or the decision; this keeps the blank in the type.
 */
export function chosen<T extends string>(value: T): T | '' {
  return value;
}

/** rcvDayT: «اليوم», «بكرا», «متأخر — date», else the date (Latin digits, D-033). */
export function useDayText(): (day: string, now: string) => string {
  const { t } = useTranslation();
  return (day, now) => {
    const kind = dayKind(day, now);
    return kind === 'later' ? day : t(`receipts.days.${kind}`, { day });
  };
}

function localDay(iso: string): Date {
  const [year, month, day] = iso.split('-').map(Number);
  return new Date(year ?? 1970, (month ?? 1) - 1, day ?? 1, 12);
}

/** The Umm al-Qura date «day/month/year» with the month's name, in Latin digits; '' if unknown. */
export function hijriDate(iso: string): string {
  try {
    const parts = new Intl.DateTimeFormat('ar-SA-u-ca-islamic-umalqura-nu-latn', {
      day: '2-digit',
      month: 'long',
      year: 'numeric',
    }).formatToParts(localDay(iso));
    const pick = (type: string) => parts.find((part) => part.type === type)?.value ?? '';
    const year = pick('year').replace(/\D/g, '');
    return [pick('day'), pick('month'), year].every(Boolean)
      ? `${pick('day')}/${pick('month')}/${year}`
      : '';
  } catch {
    return '';
  }
}
