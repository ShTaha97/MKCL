import { Paper } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import { AppShellLayout } from '@/app/AppShellLayout';
import { SystemStatus } from '@/features/system/SystemStatus';

export function HomePage() {
  const { t } = useTranslation();

  return (
    <AppShellLayout title={t('app.name')} active="home">
      <Paper withBorder p="lg">
        <SystemStatus />
      </Paper>
    </AppShellLayout>
  );
}
