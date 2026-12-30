import { Alert } from '@mantine/core';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

import { useCurrentUser } from '@/features/auth/session';

interface RequirePermissionProps {
  /** One code, or a list of which any one is enough. */
  permission: string | readonly string[];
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

  const wanted = typeof permission === 'string' ? [permission] : permission;
  if (!wanted.some((code) => user.permissions.includes(code))) {
    return (
      <Alert color="sand" variant="light">
        {t('admin.notAllowed')}
      </Alert>
    );
  }

  return children;
}
