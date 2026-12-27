import { Button } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import { setLanguage } from '@/i18n';

export function LanguageToggle() {
  const { t, i18n } = useTranslation();
  const other = i18n.language === 'ar' ? 'en' : 'ar';

  return (
    // The label is written in the language it switches to.
    <Button variant="default" lang={other} onClick={() => void setLanguage(other)}>
      {t('language.switchTo')}
    </Button>
  );
}
