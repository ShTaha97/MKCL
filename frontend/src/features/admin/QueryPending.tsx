import { Alert, Loader } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import { errorMessage } from '@/i18n/errors';

/** What a screen shows until its data arrives. */
export function QueryPending({ error }: { error: unknown }) {
  const { t } = useTranslation();

  if (error) {
    return (
      <Alert color="clay" variant="light">
        {errorMessage(error)}
      </Alert>
    );
  }
  return <Loader size="sm" aria-label={t('common.loading')} />;
}
