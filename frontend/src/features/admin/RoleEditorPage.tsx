// A role's names and permissions (D-046..D-051).
import { Alert, Button, Checkbox, Group, Stack, Text, Textarea, TextInput } from '@mantine/core';
import { useQueryClient, type QueryClient } from '@tanstack/react-query';
import { useState, type SyntheticEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate, useParams } from 'react-router';

import {
  getAccessRolesListQueryKey,
  getAccessRolesRetrieveQueryKey,
  useAccessPermissionsList,
  useAccessRolesCreate,
  useAccessRolesDestroy,
  useAccessRolesRetrieve,
  useAccessRolesUpdate,
} from '@/api/generated/access/access';
import { getAuthMeQueryKey } from '@/api/generated/auth/auth';
import type { CurrentUser, Permission, Role } from '@/api/generated/model';
import { getUsersListQueryKey, getUsersRoleOptionsQueryKey } from '@/api/generated/users/users';
import { Confirm } from '@/features/admin/AccountActions';
import classes from '@/features/admin/admin.module.css';
import { AdminDialog } from '@/features/admin/AdminDialog';
import { QueryPending } from '@/features/admin/QueryPending';
import { useLocalText } from '@/features/admin/useLocalText';
import { useCurrentUser } from '@/features/auth/session';
import { errorMessage, fieldErrors } from '@/i18n/errors';

const INPUTS = ['name_ar', 'name_en', 'description'];

/** Everything that shows a role's name or depends on what it grants. */
function refreshRoles(client: QueryClient): void {
  for (const queryKey of [
    getAccessRolesListQueryKey(),
    getUsersRoleOptionsQueryKey(),
    getUsersListQueryKey(),
    getAuthMeQueryKey(),
  ]) {
    void client.invalidateQueries({ queryKey });
  }
}

function PermissionGroups({
  permissions,
  selected,
  canGrant,
  onChange,
}: {
  permissions: Permission[];
  selected: ReadonlySet<string>;
  canGrant: (code: string) => boolean;
  onChange: (code: string, checked: boolean) => void;
}) {
  const { t, i18n } = useTranslation();
  const local = useLocalText();
  const modules = [...new Set(permissions.map((permission) => permission.module))];

  return modules.map((module) => (
    <fieldset key={module} className={classes.fieldset}>
      <legend>
        {i18n.exists(`admin.modules.${module}`) ? t(`admin.modules.${module}`) : module}
      </legend>
      <div className={classes.grid}>
        {permissions
          .filter((permission) => permission.module === module)
          .map((permission) => (
            <Checkbox
              key={permission.code}
              label={local(permission.label_ar, permission.label_en)}
              checked={selected.has(permission.code)}
              disabled={!canGrant(permission.code)}
              classNames={{
                root: classes.check,
                label: classes.checkLabel,
                inner: classes.checkInner,
              }}
              onChange={(event) => onChange(permission.code, event.currentTarget.checked)}
            />
          ))}
      </div>
    </fieldset>
  ));
}

function DeleteRole({ role, locked }: { role: Role; locked: boolean }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const navigate = useNavigate();
  const [confirming, setConfirming] = useState(false);
  const destroy = useAccessRolesDestroy({
    mutation: {
      onSuccess: async () => {
        await navigate('/admin/roles');
        client.removeQueries({ queryKey: getAccessRolesRetrieveQueryKey(role.id) });
        refreshRoles(client);
      },
    },
  });
  const inUse = role.user_count > 0;

  return (
    <Group>
      <Button
        variant="default"
        c="clay"
        mih={44}
        disabled={inUse || locked}
        onClick={() => setConfirming(true)}
      >
        {t('admin.roles.delete')}
      </Button>
      {inUse && <Text c="dimmed">{t('admin.roles.inUse', { count: role.user_count })}</Text>}
      {confirming && (
        <AdminDialog
          title={t('admin.roles.delete')}
          locked={destroy.isPending}
          onClose={() => {
            destroy.reset();
            setConfirming(false);
          }}
        >
          <Confirm
            text={t('admin.roles.deleteText')}
            pending={destroy.isPending}
            error={destroy.error}
            onCancel={() => {
              destroy.reset();
              setConfirming(false);
            }}
            onConfirm={() => destroy.mutate({ id: role.id })}
          />
        </AdminDialog>
      )}
    </Group>
  );
}

function RoleForm({
  role,
  permissions,
  me,
}: {
  role?: Role;
  permissions: Permission[];
  me: CurrentUser;
}) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const navigate = useNavigate();
  const [nameAr, setNameAr] = useState(role?.name_ar ?? '');
  const [nameEn, setNameEn] = useState(role?.name_en ?? '');
  const [description, setDescription] = useState(role?.description ?? '');
  const [selected, setSelected] = useState(() => new Set(role?.permissions));
  const [saved, setSaved] = useState(false);

  // D-050: the server refuses these too.
  const canGrant = (code: string) => me.is_admin || me.permissions.includes(code);
  const locked = role !== undefined && !role.permissions.every(canGrant);

  const create = useAccessRolesCreate({
    mutation: {
      onSuccess: async (created) => {
        refreshRoles(client);
        await navigate(`/admin/roles/${String(created.id)}`);
      },
    },
  });
  const update = useAccessRolesUpdate({
    mutation: {
      onSuccess: async (updated) => {
        const queryKey = getAccessRolesRetrieveQueryKey(updated.id);
        await client.cancelQueries({ queryKey });
        client.setQueryData(queryKey, updated);
        refreshRoles(client);
        setSaved(true);
      },
    },
  });

  const error = create.error ?? update.error;
  const errors = fieldErrors(error);
  const otherErrors = Object.entries(errors)
    .filter(([name]) => !INPUTS.includes(name))
    .flatMap(([, messages]) => messages);
  const pending = create.isPending || update.isPending;

  const edit = (set: (value: string) => void) => (event: { currentTarget: { value: string } }) => {
    set(event.currentTarget.value);
    setSaved(false);
  };

  const submit = (event: SyntheticEvent) => {
    event.preventDefault();
    if (pending || locked) return;
    setSaved(false);
    const data = {
      name_ar: nameAr,
      name_en: nameEn,
      description,
      permissions: [...selected].sort(),
    };
    if (role) update.mutate({ id: role.id, data });
    else create.mutate({ data });
  };

  return (
    <div className={classes.sheet}>
      <form className={classes.section} onSubmit={submit} noValidate>
        <Stack gap="sm">
          <TextInput
            label={t('admin.roles.nameAr')}
            value={nameAr}
            error={errors.name_ar?.join(' ')}
            aria-required
            dir="rtl"
            disabled={locked}
            onChange={edit(setNameAr)}
          />
          <TextInput
            label={t('admin.roles.nameEn')}
            value={nameEn}
            error={errors.name_en?.join(' ')}
            aria-required
            dir="ltr"
            disabled={locked}
            onChange={edit(setNameEn)}
          />
          <Textarea
            label={t('admin.roles.description')}
            value={description}
            error={errors.description?.join(' ')}
            autosize
            minRows={2}
            disabled={locked}
            onChange={edit(setDescription)}
          />
          {locked && <p className={classes.notice}>{t('admin.roles.locked')}</p>}
          <PermissionGroups
            permissions={permissions}
            selected={selected}
            canGrant={(code) => !locked && canGrant(code)}
            onChange={(code, checked) => {
              setSelected((old) => {
                const next = new Set(old);
                if (checked) next.add(code);
                else next.delete(code);
                return next;
              });
              setSaved(false);
            }}
          />
          {error && (
            <Alert color="clay" variant="light">
              {[errorMessage(error), ...otherErrors].join(' ')}
            </Alert>
          )}
          <Button
            type="submit"
            mih={44}
            className={classes.submit}
            disabled={locked}
            loading={pending}
          >
            {t('admin.roles.save')}
          </Button>
          <Text role="status" c="green" fw={500}>
            {saved ? t('admin.saved') : ''}
          </Text>
        </Stack>
      </form>
      {role && !role.is_seeded && (
        <div className={classes.section}>
          <DeleteRole role={role} locked={locked} />
        </div>
      )}
    </div>
  );
}

function Editor({ id }: { id?: number }) {
  const { data: me } = useCurrentUser();
  const permissions = useAccessPermissionsList();
  const role = useAccessRolesRetrieve(id ?? 0, { query: { enabled: id !== undefined } });
  const isNew = id === undefined;

  if (!me) return null;
  if (!permissions.data || (!isNew && !role.data)) {
    return <QueryPending error={permissions.error ?? role.error} />;
  }
  return <RoleForm role={role.data} permissions={permissions.data} me={me} />;
}

export function RoleEditorPage() {
  const { t } = useTranslation();
  const { id } = useParams();

  return (
    <div className={classes.page}>
      <Link to="/admin/roles" className={classes.link}>
        {t('admin.roles.back')}
      </Link>
      {/* Keyed: another role starts from its own values. */}
      <Editor key={id ?? 'new'} id={id === undefined ? undefined : Number(id)} />
    </div>
  );
}
