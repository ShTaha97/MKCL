// P0-T06 polish acceptance tests for D-033 (written first, by Opus):
// Latin digits 0-9 everywhere, in both languages; dates shown as YYYY-MM-DD.
import { readdirSync, readFileSync } from 'node:fs';
import { join, resolve } from 'node:path';

import { afterEach, describe, expect, it } from 'vitest';

import { setLanguage } from '@/i18n';
import { formatDate, formatNumber } from '@/i18n/format';

const ARABIC_INDIC = /[\u0660-\u0669\u06F0-\u06F9]/;

function localeFiles(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) return localeFiles(path);
    return entry.name.endsWith('.json') && /locales/.test(path) ? [path] : [];
  });
}

afterEach(async () => {
  await setLanguage('ar');
});

describe('digits (D-033)', () => {
  it('no translation file contains Arabic-Indic digits', () => {
    const files = localeFiles(resolve(__dirname, '..'));
    expect(files.length).toBeGreaterThanOrEqual(2);
    for (const file of files) {
      expect(readFileSync(file, 'utf8'), file).not.toMatch(ARABIC_INDIC);
    }
  });

  it.each(['ar', 'en'] as const)('formatNumber uses Latin digits in %s', async (lang) => {
    await setLanguage(lang);

    const text = formatNumber(1234.5);

    expect(text).not.toMatch(ARABIC_INDIC);
    expect(text.replace(/[^0-9]/g, '')).toBe('12345');
  });

  it('formatNumber keeps the decimal point readable for engineers (2.5, not 2,5) in Arabic', async () => {
    await setLanguage('ar');

    expect(formatNumber(2.5)).toBe('2.5');
  });

  it.each(['ar', 'en'] as const)('formatDate shows YYYY-MM-DD in %s', async (lang) => {
    await setLanguage(lang);

    expect(formatDate(new Date(2026, 11, 7))).toBe('2026-12-07');
  });
});
