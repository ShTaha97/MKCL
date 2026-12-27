// Every account (D-071..D-074): search, filter by status, add.
import { Badge, Button, SegmentedControl, Table, Text, TextInput } from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { keepPreviousData } from '@tanstack/react-query';
import { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import type { UserAdmin, UsersListActive } from '@/api/generated/model';
import { useUsersList } from '@/api/generated/users/users';
import { AddUserDialog } from '@/features/admin/AddUserDialog';
import classes from '@/features/admin/admin.module.css';
import { PageControls } from '@/features/admin/PageControls';
import { QueryPending } from '@/features/admin/QueryPending';
import { useLocalText } from '@/features/admin/useLocalText';
import { UserStatus } from '@/features/admin/UserStatus';

type StatusFilter = 'all' | UsersListActive;

function UserRow({ user }: { user: UserAdmin }) {
  const { t } = useTranslation();
  const local = useLocalText();

  return (
    <Table.Tr>
      <Table.Td data-label={t('admin.users.displayName')} className={classes.primary}>
        <Link to={`/admin/users/${String(user.id)}`} className={classes.link}>
          <bdi>{user.display_name || user.username}</bdi>
        </Link>
      </Table.Td>
      <Table.Td data-label={t('admin.users.username')}>
        <bdi dir="ltr">{user.username}</bdi>
      </Table.Td>
      <Table.Td data-label={t('admin.users.mobile')}>
        <bdi dir="ltr" className="num">
          {user.mobile}
        </bdi>
      </Table.Td>
      <Table.Td data-label={t('admin.users.roles')}>
        <span className={classes.tags}>
          {user.roles.map((role) => (
            <Badge key={role.id} color="gray" variant="light" tt="none">
              {local(role.name_ar, role.name_en)}
            </Badge>
          ))}
        </span>
      </Table.Td>
      <Table.Td data-label={t('admin.users.status')}>
        <span className={classes.tags}>
          <UserStatus active={user.is_active} />
          {user.must_change_password && (
            <Text component="span" size="sm" c="dimmed">
              {t('admin.users.awaitingPassword')}
            </Text>
          )}
        </span>
      </Table.Td>
    </Table.Tr>
  );
}

export function UsersPage() {
  const { t } = useTranslation();
  const [search, setSearch] = useState('');
  const [q] = useDebouncedValue(search.trim(), 300);
  const [status, setStatus] = useState<StatusFilter>('all');
  const [page, setPage] = useState(1);
  const [adding, setAdding] = useState(false);
  const addButton = useRef<HTMLButtonElement>(null);

  const { data, error } = useUsersList(
    {
      ...(q !== '' && { q }),
      ...(status !== 'all' && { active: status }),
      ...(page > 1 && { page }),
    },
    { query: { placeholderData: keepPreviousData } },
  );

  const columns = ['displayName', 'username', 'mobile', 'roles', 'status'] as const;

  return (
    <div className={classes.page}>
      <div className={classes.toolbar}>
        <TextInput
          type="search"
          label={t('admin.users.search')}
          value={search}
          className={classes.search}
          onChange={(event) => {
            setSearch(event.currentTarget.value);
            setPage(1);
          }}
        />
        <SegmentedControl
          aria-label={t('admin.users.status')}
          className={classes.segments}
          value={status}
          onChange={(value) => {
            setStatus(value);
            setPage(1);
          }}
          data={[
            { value: 'all', label: t('admin.users.filterAll') },
            { value: 'true', label: t('admin.users.filterActive') },
            { value: 'false', label: t('admin.users.filterSuspended') },
          ]}
        />
        <Button ref={addButton} mih={44} className={classes.end} onClick={() => setAdding(true)}>
          {t('admin.users.add')}
        </Button>
      </div>

      {error && data && <QueryPending error={error} />}
      {!data ? (
        <QueryPending error={error} />
      ) : (
        <div className={classes.sheet}>
          {data.results.length === 0 ? (
            <Text c="dimmed" p="lg">
              {t('admin.users.empty')}
            </Text>
          ) : (
            <Table className={classes.table}>
              <Table.Thead>
                <Table.Tr>
                  {columns.map((column) => (
                    <Table.Th key={column}>{t(`admin.users.${column}`)}</Table.Th>
                  ))}
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {data.results.map((user) => (
                  <UserRow key={user.id} user={user} />
                ))}
              </Table.Tbody>
            </Table>
          )}
        </div>
      )}
      {data && (data.next || data.previous) && (
        <PageControls
          page={page}
          count={data.count}
          hasPrevious={Boolean(data.previous)}
          hasNext={Boolean(data.next)}
          onChange={setPage}
        />
      )}

      {adding && (
        <AddUserDialog
          onClose={() => {
            setAdding(false);
            addButton.current?.focus();
          }}
        />
      )}
    </div>
  );
}
