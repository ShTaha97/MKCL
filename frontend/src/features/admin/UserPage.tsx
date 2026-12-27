// One account: details, roles and account actions (D-071..D-074).
import { Alert, Button, Stack, Text } from '@mantine/core';
import { useQueryClient } from '@tanstack/react-query';
import { useState, type SyntheticEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';

import { useAccessUserRolesUpdate } from '@/api/generated/access/access';
import { getAuthMeQueryKey } from '@/api/generated/auth/auth';
import type { CurrentUser, UserAdmin } from '@/api/generated/model';
import {
  getUsersListQueryKey,
  getUsersRetrieveQueryKey,
  useUsersRetrieve,
  useUsersRoleOptions,
  useUsersUpdate,
} from '@/api/generated/users/users';
import { AccountActions } from '@/features/admin/AccountActions';
import classes from '@/features/admin/admin.module.css';
import { DetailInputs } from '@/features/admin/DetailInputs';
import { QueryPending } from '@/features/admin/QueryPending';
import { RoleCheckboxes } from '@/features/admin/RoleCheckboxes';
import type { Details } from '@/features/admin/userFields';
import { UserStatus } from '@/features/admin/UserStatus';
import { useCurrentUser } from '@/features/auth/session';
import { errorMessage, fieldErrors } from '@/i18n/errors';
import { formatDateTime } from '@/i18n/format';

function details(user: UserAdmin): Details {
  const { display_name, email, mobile, barcode_display_name } = user;
  return { display_name, email, mobile, barcode_display_name };
}

interface SectionProps {
  user: UserAdmin;
  me: CurrentUser;
  disabled: boolean;
  onDone: (message: string) => void;
}

function DetailsForm({ user, me, disabled, onDone }: SectionProps) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [values, setValues] = useState(() => details(user));

  const update = useUsersUpdate({
    mutation: {
      onSuccess: async (updated) => {
        const queryKey = getUsersRetrieveQueryKey(user.id);
        await client.cancelQueries({ queryKey });
        client.setQueryData(queryKey, updated);
        // As the server stored them (the e-mail in lowercase).
        setValues(details(updated));
        void client.invalidateQueries({ queryKey: getUsersListQueryKey() });
        if (user.id === me.id) {
          void client.invalidateQueries({ queryKey: getAuthMeQueryKey() });
        }
        onDone(t('admin.saved'));
      },
    },
  });
  const errors = fieldErrors(update.error);

  const submit = (event: SyntheticEvent) => {
    event.preventDefault();
    if (update.isPending) return;
    onDone('');
    update.mutate({ id: user.id, data: values });
  };

  return (
    <form className={classes.section} onSubmit={submit} noValidate>
      <h3 className={classes.heading}>{t('admin.users.details')}</h3>
      <Stack gap="sm">
        {update.error && Object.keys(errors).length === 0 && (
          <Alert color="clay" variant="light">
            {errorMessage(update.error)}
          </Alert>
        )}
        <DetailInputs
          values={values}
          errors={errors}
          disabled={disabled}
          onChange={(name, value) => {
            setValues((old) => ({ ...old, [name]: value }));
            onDone('');
          }}
        />
        <Button
          type="submit"
          mih={44}
          className={classes.submit}
          disabled={disabled}
          loading={update.isPending}
        >
          {t('admin.users.saveDetails')}
        </Button>
      </Stack>
    </form>
  );
}

function RolesForm({ user, me, disabled, onDone }: SectionProps) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const options = useUsersRoleOptions();
  const [roles, setRoles] = useState(() => user.roles.map((role) => role.id).sort((a, b) => a - b));

  const update = useAccessUserRolesUpdate({
    mutation: {
      onSuccess: () => {
        void client.invalidateQueries({ queryKey: getUsersRetrieveQueryKey(user.id) });
        void client.invalidateQueries({ queryKey: getUsersListQueryKey() });
        if (user.id === me.id) {
          void client.invalidateQueries({ queryKey: getAuthMeQueryKey() });
        }
        onDone(t('admin.saved'));
      },
    },
  });

  if (!options.data) return <QueryPending error={options.error} />;

  return (
    <div className={classes.section}>
      <Stack gap="sm">
        {update.error && (
          <Alert color="clay" variant="light">
            {[errorMessage(update.error), ...(fieldErrors(update.error).roles ?? [])].join(' ')}
          </Alert>
        )}
        <RoleCheckboxes
          options={options.data}
          value={roles}
          disabled={disabled}
          onChange={(next) => {
            setRoles(next);
            onDone('');
          }}
        />
        <Button
          mih={44}
          className={classes.submit}
          disabled={disabled}
          loading={update.isPending}
          onClick={() => {
            onDone('');
            update.mutate({ id: user.id, data: { roles } });
          }}
        >
          {t('admin.users.saveRoles')}
        </Button>
      </Stack>
    </div>
  );
}

function UserSheet({ user, me }: { user: UserAdmin; me: CurrentUser }) {
  const { t } = useTranslation();
  const [message, setMessage] = useState('');
  // D-075: the server says whether the viewer may change this account.
  const protectedAccount = !user.manageable;
  const notice = user.is_superuser ? 'admin.users.superuser' : 'admin.users.moreRights';
  const section = { user, me, disabled: protectedAccount, onDone: setMessage };

  const facts = [
    { label: t('admin.users.username'), value: user.username },
    {
      label: t('admin.users.lastLogin'),
      value: user.last_login
        ? formatDateTime(new Date(user.last_login))
        : t('admin.users.neverSignedIn'),
    },
    { label: t('admin.users.joined'), value: formatDateTime(new Date(user.date_joined)) },
  ];

  return (
    <div className={classes.sheet}>
      <div className={classes.section}>
        <div className={classes.tags}>
          <h2 className={classes.title}>
            <bdi>{user.display_name || user.username}</bdi>
          </h2>
          <UserStatus active={user.is_active} />
        </div>
        <dl className={classes.facts}>
          {facts.map((fact) => (
            <div key={fact.label}>
              <dt>{fact.label}</dt>
              <dd className="num">
                <bdi>{fact.value}</bdi>
              </dd>
            </div>
          ))}
        </dl>
        {protectedAccount && <p className={classes.notice}>{t(notice)}</p>}
        {/* One region for the page, kept mounted so that results are announced. */}
        <Text role="status" c="green" fw={500}>
          {message}
        </Text>
      </div>
      <DetailsForm {...section} />
      <RolesForm {...section} />
      {!protectedAccount && user.id !== me.id && <AccountActions user={user} onDone={setMessage} />}
    </div>
  );
}

export function UserPage() {
  const { t } = useTranslation();
  const id = Number(useParams().id);
  const { data: me } = useCurrentUser();
  const { data: user, error } = useUsersRetrieve(id);

  if (!me) return null;

  return (
    <div className={classes.page}>
      <Link to="/admin/users" className={classes.link}>
        {t('admin.users.back')}
      </Link>
      {user ? <UserSheet key={user.id} user={user} me={me} /> : <QueryPending error={error} />}
    </div>
  );
}
