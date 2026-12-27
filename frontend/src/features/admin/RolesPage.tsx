// The roles and how many people hold each (D-046..D-051).
import { Badge, Button, Table } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { useAccessRolesList } from '@/api/generated/access/access';
import classes from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { useLocalText } from '@/features/admin/useLocalText';

export function RolesPage() {
  const { t } = useTranslation();
  const local = useLocalText();
  const { data, error } = useAccessRolesList();

  return (
    <div className={classes.page}>
      <div className={classes.toolbar}>
        <Button component={Link} to="/admin/roles/new" mih={44} className={classes.end}>
          {t('admin.roles.add')}
        </Button>
      </div>
      {!data ? (
        <QueryPending error={error} />
      ) : (
        <div className={classes.sheet}>
          <Table className={classes.table}>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t('admin.roles.name')}</Table.Th>
                <Table.Th>{t('admin.roles.description')}</Table.Th>
                <Table.Th className={classes.number}>{t('admin.roles.users')}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {data.map((role) => (
                <Table.Tr key={role.id}>
                  <Table.Td data-label={t('admin.roles.name')} className={classes.primary}>
                    <span className={classes.tags}>
                      <Link to={`/admin/roles/${String(role.id)}`} className={classes.link}>
                        <bdi>{local(role.name_ar, role.name_en)}</bdi>
                      </Link>
                      {role.is_seeded && (
                        <Badge color="sand" variant="light" tt="none">
                          {t('admin.roles.seeded')}
                        </Badge>
                      )}
                    </span>
                  </Table.Td>
                  <Table.Td data-label={t('admin.roles.description')}>
                    <bdi>{role.description}</bdi>
                  </Table.Td>
                  <Table.Td
                    data-label={t('admin.roles.users')}
                    className={`num ${classes.number ?? ''}`}
                  >
                    {role.user_count}
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </div>
      )}
    </div>
  );
}
