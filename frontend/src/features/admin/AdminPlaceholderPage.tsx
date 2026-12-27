import { Alert, Paper, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import { useCurrentUser } from '@/features/auth/session';

export function AdminPlaceholderPage({ permission }: { permission: string }) {
  const { t } = useTranslation();
  const { data: user } = useCurrentUser();

  if (!user) return null;

  // The server checks permissions again (D-003); this only explains an empty screen.
  if (!user.permissions.includes(permission)) {
    return (
      <Alert color="sand" variant="light">
        {t('admin.notAllowed')}
      </Alert>
    );
  }

  return (
    <Paper withBorder p="lg">
      <Text c="dimmed">{t('admin.comingSoon')}</Text>
    </Paper>
  );
}
