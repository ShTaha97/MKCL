// P0-T05 acceptance tests (written first, by Opus). Decision D-007:
// Arabic is the default and the source of truth; English is complete; direction follows language.
import { afterEach, describe, expect, it } from 'vitest';

import i18n, { LANG_STORAGE_KEY, setLanguage } from '@/i18n';
import ar from '@/i18n/locales/ar.json';
import en from '@/i18n/locales/en.json';

function flatKeys(obj: Record<string, unknown>, prefix = ''): string[] {
  return Object.entries(obj).flatMap(([key, value]) =>
    value !== null && typeof value === 'object'
      ? flatKeys(value as Record<string, unknown>, `${prefix}${key}.`)
      : [`${prefix}${key}`],
  );
}

afterEach(async () => {
  await setLanguage('ar');
  localStorage.clear();
});

describe('i18n', () => {
  it('starts in Arabic, right-to-left', () => {
    expect(i18n.language).toBe('ar');
    expect(document.documentElement.lang).toBe('ar');
    expect(document.documentElement.dir).toBe('rtl');
  });

  it('switches to English left-to-right and remembers the choice', async () => {
    await setLanguage('en');

    expect(i18n.language).toBe('en');
    expect(document.documentElement.lang).toBe('en');
    expect(document.documentElement.dir).toBe('ltr');
    expect(localStorage.getItem(LANG_STORAGE_KEY)).toBe('en');
  });

  it('has exactly the same keys in Arabic and English', () => {
    expect(flatKeys(en).sort()).toEqual(flatKeys(ar).sort());
  });

  it('has no empty translations', () => {
    for (const catalogue of [ar, en]) {
      for (const key of flatKeys(catalogue)) {
        expect(i18n.getResource(catalogue === ar ? 'ar' : 'en', 'translation', key)).not.toBe('');
      }
    }
  });
});
