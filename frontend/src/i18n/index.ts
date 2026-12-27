// D-007: Arabic is the default and the source of truth; direction follows the language.
import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';

import ar from './locales/ar.json';
import en from './locales/en.json';

export const LANG_STORAGE_KEY = 'mkcl.lang';
export type Lang = 'ar' | 'en';

function storedLanguage(): Lang {
  const stored = localStorage.getItem(LANG_STORAGE_KEY);
  return stored === 'ar' || stored === 'en' ? stored : 'ar';
}

function applyToDocument(lng: Lang): void {
  document.documentElement.lang = lng;
  document.documentElement.dir = i18n.dir(lng);
}

const initialLanguage = storedLanguage();

// Resources are bundled and `initAsync` is off, so the instance is ready on import.
void i18n.use(initReactI18next).init({
  resources: { ar: { translation: ar }, en: { translation: en } },
  lng: initialLanguage,
  fallbackLng: 'ar',
  initAsync: false,
  interpolation: { escapeValue: false },
});
applyToDocument(initialLanguage);

export async function setLanguage(lng: Lang): Promise<void> {
  await i18n.changeLanguage(lng);
  applyToDocument(lng);
  localStorage.setItem(LANG_STORAGE_KEY, lng);
}

export default i18n;
