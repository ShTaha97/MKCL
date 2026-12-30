// «طلبات الاستلام» (old #rcv): quick search, filters by state, day, technician and trial,
// the working-day hint, and a table that turns into cards under 700px (D-031).
import {
  Badge,
  Button,
  SegmentedControl,
  Select,
  Stack,
  Table,
  Text,
  TextInput,
} from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { keepPreviousData } from '@tanstack/react-query';
import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import type { Receipt, ReceiptsListParams } from '@/api/generated/model';
import { useReceiptsList, useReceiptsTechnicians } from '@/api/generated/receipts/receipts';
import adminClasses from '@/features/admin/admin.module.css';
import { PageControls } from '@/features/admin/PageControls';
import { QueryPending } from '@/features/admin/QueryPending';
import { RecordLink } from '@/features/master/Detail';
import { useCan } from '@/features/master/shared';

import { ComparisonBadges, DecisionBadge, StateBadge, TrialBadge } from './Badges';
import { DayLabel } from './DayLabel';
import classes from './receipts.module.css';
import { isLate, MANAGE, RECEIPT_ROUTES, receiptPath, REGISTER, STATES, today } from './shared';

type TrialFilter = 'all' | 'real' | 'trial';

function trialParam(value: TrialFilter): boolean | undefined {
  return value === 'all' ? undefined : value === 'trial';
}

export function ListPage() {
  const { t } = useTranslation();
  const can = useCan();
  const [search, setSearch] = useState('');
  const [q] = useDebouncedValue(search.trim(), 300);
  const [state, setState] = useState<string | null>(null);
  const [day, setDay] = useState('');
  const [technician, setTechnician] = useState<string | null>(null);
  const [trial, setTrial] = useState<TrialFilter>('all');
  const [page, setPage] = useState(1);
  const manager = can(MANAGE);
  const { data: technicians } = useReceiptsTechnicians({ query: { enabled: manager } });
  const params: ReceiptsListParams = {
    ...(q && { q }),
    ...(state && { state: state as ReceiptsListParams['state'] }),
    ...(day && { day }),
    ...(technician && { technician: Number(technician) }),
    ...(trialParam(trial) !== undefined && { is_trial: trialParam(trial) }),
    ...(page > 1 && { page }),
  };
  const { data, error } = useReceiptsList(params, {
    query: { placeholderData: keepPreviousData, staleTime: 0 },
  });
  const label = (name: string) => t(`receipts.list.${name}`);
  const now = today();
  const reset = () => setPage(1);

  const columns: {
    key: string;
    label: string;
    primary?: boolean;
    render: (row: Receipt) => ReactNode;
  }[] = [
    {
      key: 'number',
      label: label('number'),
      primary: true,
      render: (row) => (
        <span className={adminClasses.tags}>
          <RecordLink to={receiptPath(row.id)}>
            <span dir="ltr" className="num">
              {row.letter_number}
            </span>
          </RecordLink>
          {row.is_trial && <TrialBadge />}
          {row.parent !== null && (
            <Badge color="oxford" variant="light" tt="none">
              {label('recheck')}
            </Badge>
          )}
          {row.urgent && (
            <Badge color="clay" variant="light" tt="none">
              {t('receipts.urgent')}
            </Badge>
          )}
        </span>
      ),
    },
    { key: 'client', label: label('client'), render: (row) => <bdi>{row.client_name}</bdi> },
    {
      key: 'place',
      label: label('place'),
      render: (row) => (
        <>
          {row.district}{' '}
          {row.plot_number && (
            <bdi dir="ltr" className="num">
              ({row.plot_number})
            </bdi>
          )}
        </>
      ),
    },
    { key: 'kind', label: label('kind'), render: (row) => t(`receipts.kinds.${row.kind}`) },
    {
      key: 'day',
      label: label('day'),
      render: (row) => (
        <span className={adminClasses.tags}>
          <DayLabel day={row.visit_date} now={now} />
          {isLate(row, now) && (
            <Badge color="clay" variant="light" tt="none">
              {t('receipts.late')}
            </Badge>
          )}
        </span>
      ),
    },
    {
      key: 'technician',
      label: label('technician'),
      render: (row) => <bdi>{row.technician_name}</bdi>,
    },
    {
      key: 'state',
      label: label('state'),
      render: (row) => (
        <span className={adminClasses.tags}>
          <StateBadge state={row.state} />
          {!row.summary_confirmed && (
            <Badge color="sand" variant="light" tt="none">
              {t('receipts.summaryUnconfirmed')}
            </Badge>
          )}
        </span>
      ),
    },
    {
      key: 'result',
      label: label('result'),
      render: (row) => (
        <span className={adminClasses.tags}>
          <ComparisonBadges receipt={row} />
          <DecisionBadge receipt={row} />
        </span>
      ),
    },
  ];

  const narrowed =
    q !== '' || state !== null || day !== '' || technician !== null || trial !== 'all';

  return (
    <div className={classes.page}>
      <div className={adminClasses.toolbar}>
        <TextInput
          type="search"
          label={t('master.search')}
          placeholder={label('searchHint')}
          value={search}
          className={adminClasses.search}
          onChange={(event) => {
            setSearch(event.currentTarget.value);
            reset();
          }}
        />
        <Select
          label={label('state')}
          placeholder={label('allStates')}
          clearable
          value={state}
          onChange={(value) => {
            setState(value);
            reset();
          }}
          data={STATES.map((value) => ({ value, label: t(`receipts.states.${value}`) }))}
          comboboxProps={{ hideDetached: false }}
        />
        <TextInput
          type="date"
          label={label('day')}
          dir="ltr"
          value={day}
          onChange={(event) => {
            setDay(event.currentTarget.value);
            reset();
          }}
        />
        {manager && (
          <Select
            label={label('technician')}
            placeholder={label('allTechnicians')}
            clearable
            value={technician}
            onChange={(value) => {
              setTechnician(value);
              reset();
            }}
            data={(technicians ?? []).map((item) => ({ value: String(item.id), label: item.name }))}
            comboboxProps={{ hideDetached: false }}
          />
        )}
        <SegmentedControl
          className={adminClasses.segments}
          aria-label={label('trial')}
          value={trial}
          onChange={(value) => {
            setTrial(value);
            reset();
          }}
          data={(['all', 'real', 'trial'] as const).map((value) => ({
            value,
            label: label(`trials.${value}`),
          }))}
        />
        {can(REGISTER) && (
          <div className={adminClasses.end}>
            <Button component={Link} to={RECEIPT_ROUTES.new} mih={44}>
              {label('newRequest')}
            </Button>
          </div>
        )}
      </div>
      <p className={classes.hint}>{label('cutoff')}</p>

      {!data ? (
        <QueryPending error={error} />
      ) : (
        <div className={adminClasses.sheet}>
          {data.results.length === 0 ? (
            narrowed ? (
              <Text c="dimmed" p="lg">
                {t('master.noResults')}
              </Text>
            ) : (
              <Stack p="lg" gap="xs" align="flex-start">
                <Text fw={600}>{label('empty')}</Text>
                {can(REGISTER) && <Text c="dimmed">{label('emptyInvite')}</Text>}
              </Stack>
            )
          ) : (
            <Table className={adminClasses.table}>
              <Table.Thead>
                <Table.Tr>
                  {columns.map((column) => (
                    <Table.Th key={column.key}>{column.label}</Table.Th>
                  ))}
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {data.results.map((row) => (
                  <Table.Tr key={row.id}>
                    {columns.map((column) => (
                      <Table.Td
                        key={column.key}
                        data-label={column.label}
                        className={column.primary ? adminClasses.primary : undefined}
                      >
                        {column.render(row)}
                      </Table.Td>
                    ))}
                  </Table.Tr>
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
    </div>
  );
}
