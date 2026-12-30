// «الصبات»: every pour with its state, newest first. Search finds the pour number, the
// specimen code, the client and the project.
import { Badge, Button, Select, Table, Text, TextInput } from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import type { ConcretePoursListState } from '@/api/generated/model';
import { useConcretePoursList } from '@/api/generated/concrete/concrete';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { useCan } from '@/features/master/shared';

import classes from './concrete.module.css';
import { CONCRETE_ROUTES, MANAGE, pourPath, STATES } from './shared';

export function PoursPage() {
  const { t } = useTranslation();
  const can = useCan();
  const [search, setSearch] = useState('');
  const [q] = useDebouncedValue(search.trim(), 300);
  const [state, setState] = useState<string | null>(null);
  const params = {
    ...(q && { q }),
    ...(state && { state: state as ConcretePoursListState }),
  };
  const { data, error } = useConcretePoursList(params, { query: { staleTime: 0 } });

  return (
    <div className={classes.page}>
      <div className={adminClasses.toolbar}>
        <TextInput
          type="search"
          label={t('master.search')}
          placeholder={t('concrete.list.searchHint')}
          value={search}
          className={adminClasses.search}
          onChange={(event) => setSearch(event.currentTarget.value)}
        />
        <Select
          label={t('concrete.list.state')}
          placeholder={t('concrete.list.allStates')}
          clearable
          value={state}
          onChange={setState}
          data={STATES.map((value) => ({ value, label: t(`concrete.states.${value}`) }))}
          comboboxProps={{ hideDetached: false }}
        />
        {can(MANAGE) && (
          <div className={adminClasses.end}>
            <Button component={Link} to={CONCRETE_ROUTES.new} mih={44}>
              {t('concrete.list.new')}
            </Button>
          </div>
        )}
      </div>
      {!data ? (
        <QueryPending error={error} />
      ) : data.results.length === 0 ? (
        <Text c="dimmed">{t('concrete.list.empty')}</Text>
      ) : (
        <div className={adminClasses.sheet}>
          <Table className={adminClasses.table}>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t('concrete.fields.ref')}</Table.Th>
                <Table.Th>{t('concrete.fields.customer')}</Table.Th>
                <Table.Th>{t('concrete.fields.project_text')}</Table.Th>
                <Table.Th>{t('concrete.fields.code')}</Table.Th>
                <Table.Th>{t('concrete.fields.cast_date')}</Table.Th>
                <Table.Th>{t('concrete.list.state')}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {data.results.map((row) => (
                <Table.Tr key={row.id}>
                  <Table.Td className={adminClasses.primary}>
                    <Link to={pourPath(row.id)} className={adminClasses.link}>
                      <bdi dir="ltr">{row.ref}</bdi>
                    </Link>
                    {row.is_trial && (
                      <Badge ms="xs" color="gray" variant="light">
                        {t('concrete.trial')}
                      </Badge>
                    )}
                  </Table.Td>
                  <Table.Td>
                    <bdi>{row.customer_name}</bdi>
                  </Table.Td>
                  <Table.Td>{row.project_text || '—'}</Table.Td>
                  <Table.Td>
                    <bdi dir="ltr">{row.code || '—'}</bdi>
                  </Table.Td>
                  <Table.Td>
                    <bdi dir="ltr">{row.cast_date ?? '—'}</bdi>
                  </Table.Td>
                  <Table.Td>
                    <Badge variant="light">{t(`concrete.states.${row.state}`)}</Badge>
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
