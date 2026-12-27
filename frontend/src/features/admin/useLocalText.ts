import { useTranslation } from 'react-i18next';

/** Picks the Arabic or English text of something the server holds in both. */
export function useLocalText(): (arabic: string, english: string) => string {
  const { i18n } = useTranslation();
  const arabicUi = i18n.language === 'ar';
  return (arabic, english) => (arabicUi ? arabic : english);
}
