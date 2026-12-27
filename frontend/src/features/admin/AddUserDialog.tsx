// A new account; its temporary password is shown in the same dialog (D-072).
import { Alert, Button, Group, Stack, TextInput } from '@mantine/core';
import { useQueryClient } from '@tanstack/react-query';
import { useState, type SyntheticEvent } from 'react';
import { useTranslation } from 'react-i18next';

import {
  getUsersListQueryKey,
  useUsersCreate,
  useUsersRoleOptions,
} from '@/api/generated/users/users';
import { AdminDialog } from '@/features/admin/AdminDialog';
import { DetailInputs } from '@/features/admin/DetailInputs';
import { QueryPending } from '@/features/admin/QueryPending';
import { RoleCheckboxes } from '@/features/admin/RoleCheckboxes';
import { TemporaryPasswordPanel } from '@/features/admin/TemporaryPasswordPanel';
import { DETAIL_FIELDS, EMPTY_DETAILS } from '@/features/admin/userFields';
import { errorMessage, fieldErrors } from '@/i18n/errors';

const INPUTS = ['username', ...DETAIL_FIELDS.map((field) => field.name)];

export function AddUserDialog({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const options = useUsersRoleOptions();
  const [username, setUsername] = useState('');
  const [details, setDetails] = useState(EMPTY_DETAILS);
  const [roles, setRoles] = useState<number[]>([]);
  // gcTime 0: the password must not stay in the cache after the dialog closes.
  const create = useUsersCreate({
    mutation: {
      gcTime: 0,
      onSuccess: () => client.invalidateQueries({ queryKey: getUsersListQueryKey() }),
    },
  });

  const errors = fieldErrors(create.error);
  const inputError = INPUTS.some((name) => name in errors);

  const submit = (event: SyntheticEvent) => {
    event.preventDefault();
    if (create.isPending) return;
    create.mutate({ data: { username, ...details, roles } });
  };

  const password = create.data?.temporary_password;

  return (
    <AdminDialog
      title={t(password === undefined ? 'admin.users.add' : 'admin.password.title')}
      locked={create.isPending || password !== undefined}
      onClose={onClose}
    >
      {password !== undefined ? (
        <TemporaryPasswordPanel password={password} onDone={onClose} />
      ) : (
        <form onSubmit={submit} noValidate>
          <Stack gap="sm">
            {create.error && !inputError && (
              <Alert color="clay" variant="light">
                {[errorMessage(create.error), ...(errors.roles ?? [])].join(' ')}
              </Alert>
            )}
            <TextInput
              label={t('admin.users.username')}
              description={t('admin.users.usernameRules')}
              value={username}
              error={errors.username?.join(' ')}
              aria-required
              dir="ltr"
              autoComplete="off"
              autoCapitalize="none"
              onChange={(event) => setUsername(event.currentTarget.value)}
            />
            <DetailInputs
              values={details}
              errors={errors}
              onChange={(name, value) => setDetails((old) => ({ ...old, [name]: value }))}
            />
            {options.data ? (
              <RoleCheckboxes options={options.data} value={roles} onChange={setRoles} />
            ) : (
              <QueryPending error={options.error} />
            )}
            <Group justify="flex-end">
              <Button variant="default" mih={44} disabled={create.isPending} onClick={onClose}>
                {t('common.cancel')}
              </Button>
              <Button type="submit" mih={44} loading={create.isPending}>
                {t('admin.users.create')}
              </Button>
            </Group>
          </Stack>
        </form>
      )}
    </AdminDialog>
  );
}
