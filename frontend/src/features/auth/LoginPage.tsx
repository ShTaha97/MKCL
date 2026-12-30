// The sign-in screen: brand panel beside the form (D-067).
import { Alert, Button, Stack, TextInput, Title } from '@mantine/core';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState, type SyntheticEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Navigate, useLocation } from 'react-router';

import { authCsrf, authLogin } from '@/api/generated/auth/auth';
import type { LoginRequest } from '@/api/generated/model';
import classes from '@/features/auth/LoginPage.module.css';
import { PasswordField } from '@/features/auth/PasswordField';
import { landingPath, wantedPath } from '@/features/auth/section';
import { startSession, useCurrentUser } from '@/features/auth/session';
import { StrataPanel } from '@/features/auth/StrataPanel';
import { errorMessage } from '@/i18n/errors';
import { ColorSchemeToggle } from '@/shared/ColorSchemeToggle';
import { FullPageLoader } from '@/shared/FullPageLoader';
import { LanguageToggle } from '@/shared/LanguageToggle';

function LoginForm() {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [login, setLogin] = useState('');
  const [password, setPassword] = useState('');
  const [submitted, setSubmitted] = useState(false);

  const signIn = useMutation({
    mutationFn: async (data: LoginRequest) => {
      // The login request must carry the CSRF cookie's value.
      await authCsrf();
      return authLogin(data);
    },
    onSuccess: (user) => {
      startSession(client, user);
    },
  });

  const loginMissing = login.trim() === '';
  const passwordMissing = password === '';

  const submit = (event: SyntheticEvent) => {
    event.preventDefault();
    setSubmitted(true);
    if (loginMissing || passwordMissing || signIn.isPending) return;
    signIn.mutate({ login, password });
  };

  const required = (missing: boolean) => (submitted && missing ? t('errors.required') : undefined);

  return (
    <form className={classes.form} onSubmit={submit} noValidate>
      <Title order={1} size="h2">
        {t('auth.login.title')}
      </Title>
      <Stack gap="md">
        {signIn.error && (
          <Alert color="clay" variant="light">
            {errorMessage(signIn.error)}
          </Alert>
        )}
        <TextInput
          label={t('auth.login.identifier')}
          name="username"
          autoComplete="username"
          autoCapitalize="none"
          spellCheck={false}
          aria-required
          value={login}
          error={required(loginMissing)}
          onChange={(event) => {
            setLogin(event.currentTarget.value);
          }}
        />
        <PasswordField
          label={t('auth.login.password')}
          name="password"
          autoComplete="current-password"
          aria-required
          value={password}
          error={required(passwordMissing)}
          onChange={(event) => {
            setPassword(event.currentTarget.value);
          }}
        />
        <Button type="submit" loading={signIn.isPending} fullWidth mih={44}>
          {t('auth.login.submit')}
        </Button>
      </Stack>
    </form>
  );
}

export function LoginPage() {
  const { data: user, isPending } = useCurrentUser();
  // A direct link opened while signed out (GuardedLayout) is where the person goes next.
  const wanted = wantedPath(useLocation().state);

  if (isPending) return <FullPageLoader />;
  if (user) {
    return (
      <Navigate
        to={landingPath(user, wanted)}
        replace
        state={wanted === undefined ? undefined : { from: wanted }}
      />
    );
  }

  return (
    <div className={classes.page}>
      <StrataPanel />
      <main className={classes.formPanel}>
        <div className={classes.toggles}>
          <LanguageToggle />
          <ColorSchemeToggle />
        </div>
        <LoginForm />
      </main>
    </div>
  );
}
