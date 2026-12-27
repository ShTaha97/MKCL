// D-033: Latin digits 0-9 everywhere, in both languages; dates as YYYY-MM-DD.
import i18n from '@/i18n';

export function formatNumber(value: number, options?: Intl.NumberFormatOptions): string {
  const locale = i18n.language === 'ar' ? 'ar-u-nu-latn' : i18n.language;
  return new Intl.NumberFormat(locale, options).format(value);
}

/** The calendar date in the viewer's time zone. */
export function formatDate(date: Date): string {
  const pad = (part: number, length = 2) => String(part).padStart(length, '0');
  return `${pad(date.getFullYear(), 4)}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

/** Date and 24-hour time in the viewer's time zone: "2026-12-27 09:30". */
export function formatDateTime(date: Date): string {
  const pad = (part: number) => String(part).padStart(2, '0');
  return `${formatDate(date)} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}
