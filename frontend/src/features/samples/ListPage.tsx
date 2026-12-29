// «العينات» (old #samp): all samples, the receipt inbox and my open tests, with a search
// by code, client or project. The table turns into cards under 700px (D-031).
import { Badge, Button, Select, Stack, Table, Tabs, Text, TextInput } from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { keepPreviousData } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import type { SamplesListParams } from '@/api/generated/model';
import { useSamplesList } from '@/api/generated/samples/samples';
import adminClasses from '@/features/admin/admin.module.css';
import { PageControls } from '@/features/admin/PageControls';
import { QueryPending } from '@/features/admin/QueryPending';
import { RecordLink } from '@/features/master/Detail';

import { SampleStateBadge, SampleTrialBadge } from './Badges';
import classes from './samples.module.css';
import { SAMPLE_ROUTES, samplePath, STATES, TABS, type Tab } from './shared';

function isTab(value: string | null): value is Tab {
  return (TABS as readonly string[]).includes(value ?? '');
}

export function ListPage() {
  const { t } = useTranslation();
  const [tab, setTab] = useState<Tab>('all');
  const [search, setSearch] = useState('');
  const [q] = useDebouncedValue(search.trim(), 300);
  const [state, setState] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const params: SamplesListParams = {
    ...(tab !== 'all' && { tab }),
    ...(q && { q }),
    ...(state && { state: state as SamplesListParams['state'] }),
    ...(page > 1 && { page }),
  };
  const { data, error } = useSamplesList(params, {
    query: { placeholderData: keepPreviousData, staleTime: 0 },
  });
  const label = (name: string) => t(`samples.list.${name}`);
  const columns = [
    { key: 'code', label: label('code') },
    { key: 'type', label: label('type') },
    { key: 'client', label: label('client') },
    { key: 'project', label: label('project') },
    { key: 'tests', label: label('tests') },
    { key: 'state', label: label('state') },
  ] as const;

  return (
    <div className={classes.page}>
      <Tabs
        value={tab}
        onChange={(value) => {
          if (isTab(value)) {
            setTab(value);
            setPage(1);
          }
        }}
      >
        <Tabs.List>
          {TABS.map((value) => (
            <Tabs.Tab key={value} value={value}>
              {label(`tabs.${value}`)}
            </Tabs.Tab>
          ))}
        </Tabs.List>
      </Tabs>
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
        <Select
          label={label('state')}
          placeholder={label('allStates')}
          clearable
          value={state}
          onChange={(value) => {
            setState(value);
            setPage(1);
          }}
          data={STATES.map((value) => ({ value, label: t(`samples.states.${value}`) }))}
          comboboxProps={{ hideDetached: false }}
        />
        <div className={adminClasses.end}>
          <Button component={Link} to={SAMPLE_ROUTES.new} mih={44}>
            {label('new')}
          </Button>
        </div>
      </div>

      {!data ? (
        <QueryPending error={error} />
      ) : (
        <div className={adminClasses.sheet}>
          {data.results.length === 0 ? (
            <Stack p="lg" gap="xs" align="flex-start">
              <Text fw={600}>{label(`empty.${tab}`)}</Text>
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
                    <Table.Td data-label={label('code')} className={adminClasses.primary}>
                      <span className={adminClasses.tags}>
                        <RecordLink to={samplePath(row.id)}>
                          <span dir="ltr" className="num">
                            {row.code}
                          </span>
                        </RecordLink>
                        {row.is_trial && <SampleTrialBadge />}
                      </span>
                    </Table.Td>
                    <Table.Td data-label={label('type')}>
                      {t(`samples.types.${row.sample_type}`)}
                    </Table.Td>
                    <Table.Td data-label={label('client')}>
                      <bdi>{row.customer_name}</bdi>
                    </Table.Td>
                    <Table.Td data-label={label('project')}>
                      <bdi>{row.project_text}</bdi>
                    </Table.Td>
                    <Table.Td data-label={label('tests')}>
                      <span dir="ltr" className="num">
                        {row.tests_done}/{row.tests_total}
                      </span>
                      {row.tests_total > 0 && row.tests_done === row.tests_total && (
                        <Badge ms="xs" color="green" variant="light" tt="none">
                          {label('complete')}
                        </Badge>
                      )}
                    </Table.Td>
                    <Table.Td data-label={label('state')}>
                      <SampleStateBadge state={row.state} />
                    </Table.Td>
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
