// «عقود الدمك» (the core registry's `dmk` contracts): per point or per trip, with the linked
// sample of a trip contract and its payment label (shown only with `lab.money.view`).
import { Badge, Button, Stack, Table, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { useCompactionContractsList } from '@/api/generated/compaction/compaction';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { RecordLink } from '@/features/master/Detail';

import { TrialBadge } from './Badges';
import { COMPACTION_ROUTES, contractPath } from './shared';

export function ContractsPage() {
  const { t } = useTranslation();
  const { data, error } = useCompactionContractsList(undefined, { query: { staleTime: 0 } });
  const label = (name: string) => t(`compaction.contracts.${name}`);

  return (
    <div className={adminClasses.page}>
      <div className={adminClasses.toolbar}>
        <div className={adminClasses.end}>
          <Button component={Link} to={COMPACTION_ROUTES.newContract} mih={44}>
            {label('new')}
          </Button>
        </div>
      </div>
      {!data ? (
        <QueryPending error={error} />
      ) : data.results.length === 0 ? (
        <Stack p="lg">
          <Text c="dimmed">{label('empty')}</Text>
        </Stack>
      ) : (
        <div className={adminClasses.sheet}>
          <Table className={adminClasses.table}>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{label('number')}</Table.Th>
                <Table.Th>{label('client')}</Table.Th>
                <Table.Th>{label('type')}</Table.Th>
                <Table.Th>{label('sample')}</Table.Th>
                <Table.Th>{label('payLabel')}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {data.results.map((row) => (
                <Table.Tr key={row.id}>
                  <Table.Td data-label={label('number')} className={adminClasses.primary}>
                    <span className={adminClasses.tags}>
                      <RecordLink to={contractPath(row.id)}>
                        <span dir="ltr" className="num">
                          {row.number}
                        </span>
                      </RecordLink>
                      {row.is_trial && <TrialBadge />}
                    </span>
                  </Table.Td>
                  <Table.Td data-label={label('client')}>
                    <bdi>{row.customer_name}</bdi>
                  </Table.Td>
                  <Table.Td data-label={label('type')}>{label(`types.${row.ctype}`)}</Table.Td>
                  <Table.Td data-label={label('sample')}>
                    {row.sample_code ? (
                      <Badge variant="light" tt="none" dir="ltr">
                        {row.sample_code}
                      </Badge>
                    ) : (
                      '—'
                    )}
                  </Table.Td>
                  <Table.Td data-label={label('payLabel')}>{row.pay_label ?? '—'}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </div>
      )}
    </div>
  );
}
