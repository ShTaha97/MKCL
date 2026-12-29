// «طلبات الدمك» (old dmk lists): in progress, issued and the distribution board, with a
// quick search; a table that turns into cards under 700px (D-031).
import { Badge, Button, SegmentedControl, Stack, Table, Text, TextInput } from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { keepPreviousData } from '@tanstack/react-query';
import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { useCompactionList } from '@/api/generated/compaction/compaction';
import type {
  CompactionListParams,
  CompactionListTab,
  CompactionRequest,
} from '@/api/generated/model';
import adminClasses from '@/features/admin/admin.module.css';
import { PageControls } from '@/features/admin/PageControls';
import { QueryPending } from '@/features/admin/QueryPending';
import { RecordLink } from '@/features/master/Detail';
import { useCan } from '@/features/master/shared';

import { ResultBadge, StateBadge, TrialBadge } from './Badges';
import { COMPACTION_ROUTES, MANAGE, requestPath } from './shared';

const TABS = ['progress', 'board', 'issued'] as const satisfies readonly CompactionListTab[];

export function ListPage() {
  const { t } = useTranslation();
  const can = useCan();
  const [search, setSearch] = useState('');
  const [q] = useDebouncedValue(search.trim(), 300);
  const [tab, setTab] = useState<CompactionListTab>('progress');
  const [page, setPage] = useState(1);
  const params: CompactionListParams = { tab, ...(q && { q }), ...(page > 1 && { page }) };
  const { data, error } = useCompactionList(params, {
    query: { placeholderData: keepPreviousData, staleTime: 0 },
  });
  const label = (name: string) => t(`compaction.list.${name}`);

  const columns: {
    key: string;
    label: string;
    primary?: boolean;
    render: (row: CompactionRequest) => ReactNode;
  }[] = [
    {
      key: 'number',
      label: label('number'),
      primary: true,
      render: (row) => (
        <span className={adminClasses.tags}>
          <RecordLink to={requestPath(row.id)}>
            <span dir="ltr" className="num">
              {row.number}
            </span>
          </RecordLink>
          {row.is_trial && <TrialBadge />}
          {row.urgent && (
            <Badge color="clay" variant="light" tt="none">
              {t('compaction.urgent')}
            </Badge>
          )}
        </span>
      ),
    },
    { key: 'client', label: label('client'), render: (row) => <bdi>{row.customer_name}</bdi> },
    {
      key: 'project',
      label: label('project'),
      render: (row) => <bdi>{row.project_text || row.address || '—'}</bdi>,
    },
    {
      key: 'template',
      label: label('template'),
      render: (row) => t(`compaction.templates.${row.template}`),
    },
    {
      key: 'technician',
      label: label('technician'),
      render: (row) => <bdi>{row.technician_name}</bdi>,
    },
    { key: 'state', label: label('state'), render: (row) => <StateBadge state={row.state} /> },
    { key: 'result', label: label('result'), render: (row) => <ResultBadge result={row.result} /> },
  ];

  return (
    <div className={adminClasses.page}>
      <div className={adminClasses.toolbar}>
        <TextInput
          type="search"
          label={t('master.search')}
          placeholder={label('searchHint')}
          value={search}
          className={adminClasses.search}
          onChange={(event) => {
            setSearch(event.currentTarget.value);
            setPage(1);
          }}
        />
        <SegmentedControl
          className={adminClasses.segments}
          aria-label={label('tabs')}
          value={tab}
          onChange={(value) => {
            setTab(value);
            setPage(1);
          }}
          data={TABS.map((value) => ({ value, label: label(`tab.${value}`) }))}
        />
        {can(MANAGE) && (
          <div className={adminClasses.end}>
            <Button component={Link} to={COMPACTION_ROUTES.new} mih={44}>
              {label('newRequest')}
            </Button>
          </div>
        )}
      </div>
      {!data ? (
        <QueryPending error={error} />
      ) : (
        <div className={adminClasses.sheet}>
          {data.results.length === 0 ? (
            <Stack p="lg" gap="xs" align="flex-start">
              <Text c="dimmed">{q ? t('master.noResults') : label('empty')}</Text>
            </Stack>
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
