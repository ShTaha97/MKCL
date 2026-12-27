import { Alert } from '@mantine/core';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

import { useCurrentUser } from '@/features/auth/session';

interface RequirePermissionProps {
  permission: string;
  children: ReactNode;
}

/**
 * Explains an empty screen, and keeps it from asking for data it may not have. The
 * server checks permissions again (D-003).
 */
export function RequirePermission({ permission, children }: RequirePermissionProps) {
  const { t } = useTranslation();
  const { data: user } = useCurrentUser();

  if (!user) return null;

  if (!user.permissions.includes(permission)) {
    return (
      <Alert color="sand" variant="light">
        {t('admin.notAllowed')}
      </Alert>
    );
  }

  return children;
}
