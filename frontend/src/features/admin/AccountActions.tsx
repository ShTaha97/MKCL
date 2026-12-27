// Suspend, reactivate and temporary password, each behind a confirmation (D-072, D-073).
import { Alert, Button, Group, Stack, Text } from '@mantine/core';
import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { UserAdmin } from '@/api/generated/model';
import {
  getUsersListQueryKey,
  getUsersRetrieveQueryKey,
  useUsersReactivate,
  useUsersSuspend,
  useUsersTemporaryPassword,
} from '@/api/generated/users/users';
import classes from '@/features/admin/admin.module.css';
import { AdminDialog } from '@/features/admin/AdminDialog';
import { TemporaryPasswordPanel } from '@/features/admin/TemporaryPasswordPanel';
import { errorMessage } from '@/i18n/errors';

interface ConfirmProps {
  text: string;
  pending: boolean;
  error: unknown;
  onConfirm: () => void;
  onCancel: () => void;
}

export function Confirm({ text, pending, error, onConfirm, onCancel }: ConfirmProps) {
  const { t } = useTranslation();

  return (
    <Stack gap="md">
      {Boolean(error) && (
        <Alert color="clay" variant="light">
          {errorMessage(error)}
        </Alert>
      )}
      <Text>{text}</Text>
      <Group justify="flex-end">
        <Button variant="default" mih={44} disabled={pending} onClick={onCancel}>
          {t('common.cancel')}
        </Button>
        <Button mih={44} loading={pending} onClick={onConfirm}>
          {t('common.confirm')}
        </Button>
      </Group>
    </Stack>
  );
}

interface ActionDialogProps {
  user: UserAdmin;
  onClose: () => void;
}

function ActivationDialog({
  user,
  onClose,
  onDone,
}: ActionDialogProps & { onDone: (message: string) => void }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const suspending = user.is_active;

  const onSuccess = async (updated: UserAdmin) => {
    const queryKey = getUsersRetrieveQueryKey(user.id);
    await client.cancelQueries({ queryKey });
    // The answer is the fresh account.
    client.setQueryData(queryKey, updated);
    void client.invalidateQueries({ queryKey: getUsersListQueryKey() });
    onDone(t(suspending ? 'admin.users.suspendDone' : 'admin.users.reactivateDone'));
    onClose();
  };
  const suspend = useUsersSuspend({ mutation: { onSuccess } });
  const reactivate = useUsersReactivate({ mutation: { onSuccess } });
  const action = suspending ? suspend : reactivate;

  return (
    <AdminDialog
      title={t(suspending ? 'admin.users.suspend' : 'admin.users.reactivate')}
      locked={action.isPending}
      onClose={onClose}
    >
      <Confirm
        text={t(suspending ? 'admin.users.suspendText' : 'admin.users.reactivateText')}
        pending={action.isPending}
        error={action.error}
        onCancel={onClose}
        onConfirm={() => action.mutate({ id: user.id })}
      />
    </AdminDialog>
  );
}

function PasswordDialog({ user, onClose }: ActionDialogProps) {
  const { t } = useTranslation();
  const client = useQueryClient();
  // gcTime 0: the password must not stay in the cache after the dialog closes.
  const issue = useUsersTemporaryPassword({
    mutation: {
      gcTime: 0,
      onSuccess: () => {
        void client.invalidateQueries({ queryKey: getUsersRetrieveQueryKey(user.id) });
        void client.invalidateQueries({ queryKey: getUsersListQueryKey() });
      },
    },
  });
  const password = issue.data?.temporary_password;

  return (
    <AdminDialog
      title={t(password === undefined ? 'admin.users.newPassword' : 'admin.password.title')}
      locked={issue.isPending || password !== undefined}
      onClose={onClose}
    >
      {password === undefined ? (
        <Confirm
          text={t('admin.users.newPasswordText')}
          pending={issue.isPending}
          error={issue.error}
          onCancel={onClose}
          onConfirm={() => issue.mutate({ id: user.id })}
        />
      ) : (
        <TemporaryPasswordPanel password={password} onDone={onClose} />
      )}
    </AdminDialog>
  );
}

export function AccountActions({
  user,
  onDone,
}: {
  user: UserAdmin;
  onDone: (message: string) => void;
}) {
  const { t } = useTranslation();
  const [open, setOpen] = useState<'activation' | 'password' | null>(null);
  const close = () => setOpen(null);

  return (
    <section className={classes.section}>
      <h3 className={classes.heading}>{t('admin.users.account')}</h3>
      <Group>
        <Button variant="default" mih={44} onClick={() => setOpen('activation')}>
          {t(user.is_active ? 'admin.users.suspend' : 'admin.users.reactivate')}
        </Button>
        <Button variant="default" mih={44} onClick={() => setOpen('password')}>
          {t('admin.users.newPassword')}
        </Button>
      </Group>
      {open === 'activation' && <ActivationDialog user={user} onClose={close} onDone={onDone} />}
      {open === 'password' && <PasswordDialog user={user} onClose={close} />}
    </section>
  );
}
