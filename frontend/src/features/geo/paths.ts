// The trial tools' paths and permission (D-147 #5), and the screen language's name.
import { useTranslation } from 'react-i18next';

import type { Bilingual } from './uscs';

export const GEO_PERMISSION = 'lab.geo_tools.use';

export const GEO_ROUTES = {
  uscs: '/lab/geo/uscs',
  sieve: '/lab/geo/sieve',
  sievePrint: '/lab/geo/sieve/print',
  log: '/lab/geo/log',
  logPrint: '/lab/geo/log/print',
} as const;

/** The name in the screen's language. */
export function useLocalName(): (name: Bilingual) => string {
  const { i18n } = useTranslation();
  const lang = i18n.language.startsWith('en') ? 'en' : 'ar';
  return (name) => name[lang];
}
