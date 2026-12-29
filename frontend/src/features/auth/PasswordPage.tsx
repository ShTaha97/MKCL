// Changing a password (D-045): forced for a temporary one, otherwise from the menu.
import { Alert, Button, Stack, Text, Title } from '@mantine/core';
import { useQueryClient } from '@tanstack/react-query';
import { useState, type SyntheticEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { useLocation, useNavigate } from 'react-router';

import { useAuthPasswordChange } from '@/api/generated/auth/auth';
import type { CurrentUser } from '@/api/generated/model';
import { GateFrame } from '@/features/auth/GateFrame';
import { PasswordField } from '@/features/auth/PasswordField';
import classes from '@/features/auth/PasswordPage.module.css';
import { landingPath, wantedPath } from '@/features/auth/section';
import { updateCurrentUser, useCurrentUser } from '@/features/auth/session';
import { errorMessage, fieldErrors } from '@/i18n/errors';

const EMPTY = { current: '', next: '', confirm: '' };
type Field = keyof typeof EMPTY;

// The API's name for each field it can reject.
const SERVER_NAMES = { current: 'current_password', next: 'new_password' } as const;

function PasswordForm({ user }: { user: CurrentUser }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const navigate = useNavigate();
  // A link opened before signing in, kept through the forced change (D-140 #2).
  const wanted = wantedPath(useLocation().state);
  const [values, setValues] = useState(EMPTY);
  const [submitted, setSubmitted] = useState(false);
  const [saved, setSaved] = useState(false);
  const forced = user.must_change_password;

  const change = useAuthPasswordChange({
    mutation: {
      onSuccess: (updated) => {
        updateCurrentUser(client, updated);
        setValues(EMPTY);
        setSubmitted(false);
        if (forced) {
          void navigate(landingPath(updated, wanted), {
            replace: true,
            state: wanted === undefined ? undefined : { from: wanted },
          });
        } else setSaved(true);
      },
    },
  });

  const mismatch = values.confirm !== values.next;
  const serverErrors = fieldErrors(change.error);
  const shownServerError = Object.values(SERVER_NAMES).some((name) => name in serverErrors);

  const errorFor = (field: Field) => {
    if (submitted && values[field] === '') return t('errors.required');
    if (field === 'confirm') {
      return submitted && mismatch ? t('auth.password.mismatch') : undefined;
    }
    const messages = serverErrors[SERVER_NAMES[field]];
    return messages && <span className={classes.errors}>{messages.join('\n')}</span>;
  };

  const bind = (field: Field) => ({
    value: values[field],
    error: errorFor(field),
    'aria-required': true,
    onChange: (event: SyntheticEvent<HTMLInputElement>) => {
      const { value } = event.currentTarget;
      setValues((previous) => ({ ...previous, [field]: value }));
      setSaved(false);
    },
  });

  const submit = (event: SyntheticEvent) => {
    event.preventDefault();
    setSubmitted(true);
    setSaved(false);
    change.reset();
    if (Object.values(values).includes('') || mismatch || change.isPending) return;
    change.mutate({ data: { current_password: values.current, new_password: values.next } });
  };

  return (
    <form onSubmit={submit} noValidate>
      <Stack gap="md">
        {change.error && !shownServerError && (
          <Alert color="clay" variant="light">
            {errorMessage(change.error)}
          </Alert>
        )}
        <PasswordField
          label={t('auth.password.current')}
          autoComplete="current-password"
          {...bind('current')}
        />
        <PasswordField
          label={t('auth.password.new')}
          description={t('auth.password.rules')}
          autoComplete="new-password"
          {...bind('next')}
        />
        <PasswordField
          label={t('auth.password.confirm')}
          autoComplete="new-password"
          {...bind('confirm')}
        />
        <Button type="submit" loading={change.isPending} mih={44} className={classes.save}>
          {t('auth.password.save')}
        </Button>
        {/* Stays mounted so screen readers announce the result. */}
        <Text role="status" c="green" fw={500}>
          {saved ? t('auth.password.saved') : ''}
        </Text>
      </Stack>
    </form>
  );
}

export function PasswordPage() {
  const { t } = useTranslation();
  const { data: user } = useCurrentUser();

  if (!user) return null;

  if (user.must_change_password) {
    return (
      <GateFrame>
        <Title order={1} size="h3" mb="xs">
          {t('auth.password.forcedTitle')}
        </Title>
        <Text c="dimmed" mb="lg">
          {t('auth.password.forcedIntro')}
        </Text>
        <PasswordForm user={user} />
      </GateFrame>
    );
  }

  return (
    <div className={classes.sheet}>
      <PasswordForm user={user} />
    </div>
  );
}
