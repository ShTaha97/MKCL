// Soil requests (P6-T02): search, stage filter, trial badge; a table that turns into cards
// under 700px (D-031). Registering opens the «اتفاق» form.
import { Badge, Button, Select, Stack, Table, Text, TextInput } from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { keepPreviousData } from '@tanstack/react-query';
import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

import type { SoilProject } from '@/api/generated/model';
import { useSoilProjectsList } from '@/api/generated/soil/soil';
import classes from '@/features/admin/admin.module.css';
import { PageControls } from '@/features/admin/PageControls';
import { QueryPending } from '@/features/admin/QueryPending';
import { RecordLink } from '@/features/master/Detail';
import { useCan } from '@/features/master/shared';
import { formatDate } from '@/i18n/format';

import { ProjectForm } from './ProjectForm';
import { projectPath, STAGES } from './shared';
import { StageBadge, TrialBadge } from './StageBadge';

export function ProjectsPage() {
  const { t } = useTranslation();
  const can = useCan();
  const [search, setSearch] = useState('');
  const [q] = useDebouncedValue(search.trim(), 300);
  const [stage, setStage] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [adding, setAdding] = useState(false);
  const { data, error } = useSoilProjectsList(
    { ...(q && { q }), ...(stage && { stage: Number(stage) }), ...(page > 1 && { page }) },
    { query: { placeholderData: keepPreviousData } },
  );
  const label = (name: string) => t(`soil.list.${name}`);
  const mayRegister = can('lab.soil.register');

  const columns: {
    key: string;
    label: string;
    primary?: boolean;
    render: (row: SoilProject) => ReactNode;
  }[] = [
    {
      key: 'mg',
      label: label('mg'),
      primary: true,
      render: (row) => (
        <span className={classes.tags}>
          <RecordLink to={projectPath(row.id)}>
            <span dir="ltr" className="num">
              {row.mg}
            </span>
          </RecordLink>
          {row.is_trial && <TrialBadge />}
          {row.priority === 'urgent' && (
            <Badge color="clay" variant="light" tt="none">
              {t('soil.priorities.urgent')}
            </Badge>
          )}
        </span>
      ),
    },
    { key: 'customer', label: label('customer'), render: (row) => <bdi>{row.customer_name}</bdi> },
    { key: 'district', label: label('district'), render: (row) => row.district },
    {
      key: 'plot',
      label: label('plot'),
      render: (row) =>
        (row.plan || row.plot_number) && (
          <bdi dir="ltr" className="num">
            {[row.plan, row.plot_number].filter(Boolean).join(' / ')}
          </bdi>
        ),
    },
    {
      key: 'stage',
      label: label('stage'),
      render: (row) => <StageBadge stage={row.stage ?? 1} delivered={Boolean(row.delivered_at)} />,
    },
    {
      key: 'opened',
      label: label('opened'),
      render: (row) =>
        row.created_at && (
          <bdi dir="ltr" className="num">
            {formatDate(new Date(row.created_at))}
          </bdi>
        ),
    },
  ];

  const narrowed = q !== '' || stage !== null;

  return (
    <div className={classes.page}>
      <div className={classes.toolbar}>
        <TextInput
          type="search"
          label={t('master.search')}
          placeholder={label('searchHint')}
          value={search}
          className={classes.search}
          onChange={(event) => {
            setSearch(event.currentTarget.value);
            setPage(1);
          }}
        />
        <Select
          label={label('stage')}
          placeholder={label('allStages')}
          clearable
          value={stage}
          onChange={(value) => {
            setStage(value);
            setPage(1);
          }}
          data={STAGES.map((value) => ({
            value: String(value),
            label: `${String(value)}. ${t(`soil.stages.${String(value)}`)}`,
          }))}
          comboboxProps={{ hideDetached: false }}
        />
        {mayRegister && (
          <div className={classes.end}>
            <Button mih={44} onClick={() => setAdding(true)}>
              {label('register')}
            </Button>
          </div>
        )}
      </div>

      {!data ? (
        <QueryPending error={error} />
      ) : (
        <div className={classes.sheet}>
          {data.results.length === 0 ? (
            narrowed ? (
              <Text c="dimmed" p="lg">
                {t('master.noResults')}
              </Text>
            ) : (
              <Stack p="lg" gap="xs" align="flex-start">
                <Text fw={600}>{label('empty')}</Text>
                {mayRegister && <Text c="dimmed">{label('emptyInvite')}</Text>}
              </Stack>
            )
          ) : (
            <Table className={classes.table}>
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
                        className={column.primary ? classes.primary : undefined}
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
      {adding && <ProjectForm onClose={() => setAdding(false)} />}
    </div>
  );
}
