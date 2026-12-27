// The frame for the signed-in screens that come before the app shell.
import { Alert, Button } from '@mantine/core';
import { IconLogout } from '@tabler/icons-react';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

import classes from '@/features/auth/GateFrame.module.css';
import { useSignOut } from '@/features/auth/useSignOut';
import { errorMessage } from '@/i18n/errors';
import { ColorSchemeToggle } from '@/shared/ColorSchemeToggle';
import { LanguageToggle } from '@/shared/LanguageToggle';

export function GateFrame({ children }: { children: ReactNode }) {
  const { t } = useTranslation();
  const { signOut, isPending, error } = useSignOut();

  return (
    <div className={classes.page}>
      <header className={classes.bar}>
        <span className={classes.product}>{t('app.name')}</span>
        <LanguageToggle />
        <ColorSchemeToggle />
      </header>
      <main className={classes.main}>
        <div className={classes.sheet}>{children}</div>
        {error && (
          <Alert color="clay" variant="light">
            {errorMessage(error)}
          </Alert>
        )}
        <Button
          variant="subtle"
          mih={44}
          className={classes.signOut}
          loading={isPending}
          onClick={signOut}
          leftSection={<IconLogout size={18} stroke={1.8} aria-hidden="true" />}
        >
          {t('nav.signOut')}
        </Button>
      </main>
    </div>
  );
}
