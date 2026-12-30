// The report register (spec §4.2, §4.4): 50 per page, newest first, with filters, a
// search box, an Excel export of the current filter and bulk final approval (D-116).
// A table on wide screens, cards under 700px (D-031).
import { Button, Checkbox, Select, Stack, Table, Text, TextInput } from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { keepPreviousData } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useSearchParams } from 'react-router';

import { useBarcodeReportsList, useBarcodeTypesList } from '@/api/generated/barcode/barcode';
import type { BarcodeReportsListParams, ReportRow } from '@/api/generated/model';
import adminClasses from '@/features/admin/admin.module.css';
import { PageControls } from '@/features/admin/PageControls';
import { QueryPending } from '@/features/admin/QueryPending';
import classes from '@/features/barcode/barcode.module.css';
import { BulkApproveButton, BulkStatus } from '@/features/barcode/BulkApprove';
import { PersonSelect } from '@/features/barcode/PersonSelect';
import {
  BARCODE_ROUTES,
  rememberClosedJob,
  reportPath,
  STATUSES,
  useBulkJob,
  useRecoverBulkJob,
} from '@/features/barcode/shared';
import { RecordPicker, type PickedRecord } from '@/features/master/RecordPicker';
import { useCan } from '@/features/master/shared';
import { formatDate } from '@/i18n/format';
import { ReportStatusBadge, type ReportStatus } from '@/shared/ReportStatusBadge';

type Filters = Omit<BarcodeReportsListParams, 'page' | 'q'>;

function initialFilters(query: URLSearchParams): Filters {
  const status = query.get('status');
  return {
    ...(status !== null && /^[0-7]$/.test(status) && { status: Number(status) as ReportStatus }),
    ...(query.get('my_tasks') === 'true' && { my_tasks: true }),
  };
}

function useReportFilters() {
  const [query] = useSearchParams();
  const [search, setSearch] = useState(query.get('q') ?? '');
  const [q] = useDebouncedValue(search.trim(), 300);
  const [filters, setFilters] = useState<Filters>(() => initialFilters(query));
  const [project, setProject] = useState<PickedRecord | null>(null);
  const [office, setOffice] = useState<PickedRecord | null>(null);
  const [page, setPage] = useState(1);

  const change = (next: Partial<Filters>) => {
    setFilters((old) => {
      const merged: Record<string, unknown> = { ...old, ...next };
      // A cleared filter is left out of the query.
      const kept: Filters = Object.fromEntries(
        Object.entries(merged).filter(
          ([, value]) => value !== undefined && value !== '' && value !== false,
        ),
      );
      return kept;
    });
    setPage(1);
  };

  const params: BarcodeReportsListParams = {
    ...filters,
    ...(q !== '' && { q }),
  };
  return {
    search,
    setSearch: (value: string) => {
      setSearch(value);
      setPage(1);
    },
    filters,
    change,
    project,
    setProject: (value: PickedRecord | null) => {
      setProject(value);
      change({ project: value?.id });
    },
    office,
    setOffice: (value: PickedRecord | null) => {
      setOffice(value);
      change({ office: value?.id });
    },
    page,
    setPage,
    params,
    narrowed: Object.keys(params).length > 0,
  };
}

/** The address of the Excel file of what the list shows now (D-116, D-118 §12). */
function exportUrl(params: BarcodeReportsListParams): string {
  const query = new URLSearchParams(
    Object.entries(params).map(([key, value]) => [key, String(value)]),
  );
  const text = query.toString();
  return `/api/v1/barcode/reports/export/${text ? `?${text}` : ''}`;
}

function ReportFilters({ state }: { state: ReturnType<typeof useReportFilters> }) {
  const { t } = useTranslation();
  const { data: types } = useBarcodeTypesList({ query: { staleTime: 5 * 60_000 } });
  const { filters, change } = state;
  const label = (name: string) => t(`barcode.list.${name}`);

  return (
    <div className={classes.filters}>
      <TextInput
        type="search"
        label={t('master.search')}
        placeholder={label('searchHint')}
        className={classes.wide}
        value={state.search}
        onChange={(event) => state.setSearch(event.currentTarget.value)}
      />
      <Select
        label={label('status')}
        placeholder={label('all')}
        clearable
        data={STATUSES.map((status) => ({
          value: String(status),
          label: t(`report.status.${String(status)}`),
        }))}
        value={filters.status === undefined ? null : String(filters.status)}
        onChange={(value) =>
          change({ status: value === null ? undefined : (Number(value) as ReportStatus) })
        }
        comboboxProps={{ hideDetached: false }}
      />
      <Select
        label={label('type')}
        placeholder={label('all')}
        clearable
        searchable
        data={(types ?? []).map((type) => ({ value: String(type.id), label: type.name }))}
        value={filters.type === undefined ? null : String(filters.type)}
        onChange={(value) => change({ type: value === null ? undefined : Number(value) })}
        comboboxProps={{ hideDetached: false }}
      />
      <RecordPicker
        kind="projects"
        label={label('project')}
        value={state.project}
        onChange={state.setProject}
      />
      <RecordPicker
        kind="offices"
        label={label('office')}
        value={state.office}
        onChange={state.setOffice}
      />
      <PersonSelect
        label={label('person')}
        placeholder={label('all')}
        value={filters.person ?? null}
        onChange={(person) => change({ person: person ?? undefined })}
      />
      <TextInput
        label={label('from')}
        type="date"
        dir="ltr"
        value={filters.created_from ?? ''}
        onChange={(event) => change({ created_from: event.currentTarget.value })}
      />
      <TextInput
        label={label('to')}
        type="date"
        dir="ltr"
        value={filters.created_to ?? ''}
        onChange={(event) => change({ created_to: event.currentTarget.value })}
      />
      <div className={classes.check}>
        <Checkbox
          label={label('myTasks')}
          checked={filters.my_tasks ?? false}
          onChange={(event) => change({ my_tasks: event.currentTarget.checked })}
        />
      </div>
    </div>
  );
}

interface RowProps {
  row: ReportRow;
  selectable: boolean;
  selected: boolean;
  onSelect: (checked: boolean) => void;
  withSelect: boolean;
}

function ReportRowView({ row, selectable, selected, onSelect, withSelect }: RowProps) {
  const { t } = useTranslation();
  const label = (name: string) => t(`barcode.list.${name}`);

  return (
    <Table.Tr>
      {withSelect && (
        <Table.Td data-label={label('select')} className={classes.select}>
          {selectable && (
            <Checkbox
              aria-label={t('barcode.list.selectOne', { number: row.number })}
              checked={selected}
              onChange={(event) => onSelect(event.currentTarget.checked)}
            />
          )}
        </Table.Td>
      )}
      <Table.Td data-label={label('number')} className={adminClasses.primary}>
        <Link to={reportPath(row.id)} className={adminClasses.link}>
          <bdi dir="ltr" className={`num ${classes.nowrap ?? ''}`}>
            {row.number}
          </bdi>
        </Link>
      </Table.Td>
      <Table.Td data-label={label('type')}>{row.type.name}</Table.Td>
      <Table.Td data-label={label('status')}>
        <ReportStatusBadge status={row.status} />
      </Table.Td>
      <Table.Td data-label={label('project')}>
        <bdi>{row.project?.name}</bdi>
      </Table.Td>
      <Table.Td data-label={label('customer')}>
        <bdi>{row.project?.customer.name}</bdi>
      </Table.Td>
      <Table.Td data-label={label('office')}>
        <bdi>{row.office?.name}</bdi>
      </Table.Td>
      <Table.Td data-label={label('responsible')}>
        <bdi>{row.responsible?.display_name}</bdi>
      </Table.Td>
      <Table.Td data-label={label('created')} className="num">
        <bdi dir="ltr" className={classes.nowrap}>
          {formatDate(new Date(row.created_at))}
        </bdi>
      </Table.Td>
    </Table.Tr>
  );
}

export function ReportsPage() {
  const { t } = useTranslation();
  const can = useCan();
  const state = useReportFilters();
  const [selected, setSelected] = useState<number[]>([]);
  const [jobId, setJobId] = useBulkJob();
  const { data, error } = useBarcodeReportsList(
    { ...state.params, ...(state.page > 1 && { page: state.page }) },
    { query: { placeholderData: keepPreviousData } },
  );
  const bulk = can('barcode.report.final_approve');
  useRecoverBulkJob(bulk, jobId, setJobId);
  const label = (name: string) => t(`barcode.list.${name}`);
  const awaiting = (data?.results ?? []).filter((row) => row.status === 7).map((row) => row.id);
  const allPicked = awaiting.length > 0 && awaiting.every((id) => selected.includes(id));

  const toggle = (id: number, checked: boolean) =>
    setSelected((old) => (checked ? [...old, id] : old.filter((other) => other !== id)));

  return (
    <div className={adminClasses.page}>
      <ReportFilters state={state} />
      <div className={adminClasses.toolbar}>
        {data && (
          <Text c="dimmed" className="num">
            {t('barcode.list.count', { count: data.count })}
          </Text>
        )}
        <div className={`${adminClasses.end ?? ''} ${adminClasses.tags ?? ''}`}>
          {bulk && (
            <BulkApproveButton
              selected={selected}
              onStarted={(id) => {
                setSelected([]);
                setJobId(id);
              }}
            />
          )}
          <Button component="a" href={exportUrl(state.params)} download variant="default" mih={44}>
            {label('export')}
          </Button>
          {can('barcode.report.create') && (
            <Button component={Link} to={BARCODE_ROUTES.add} mih={44}>
              {t('barcode.add.title')}
            </Button>
          )}
        </div>
      </div>
      {jobId !== null && (
        <BulkStatus
          id={jobId}
          onClose={() => {
            rememberClosedJob(jobId);
            setJobId(null);
          }}
        />
      )}

      {Boolean(error) && data && <QueryPending error={error} />}
      {!data ? (
        <QueryPending error={error} />
      ) : (
        <div className={adminClasses.sheet}>
          {data.results.length === 0 ? (
            <Stack p="lg" gap="xs">
              <Text c="dimmed">{state.narrowed ? t('master.noResults') : label('empty')}</Text>
            </Stack>
          ) : (
            <Table className={adminClasses.table}>
              <Table.Thead>
                <Table.Tr>
                  {bulk && (
                    <Table.Th className={classes.select}>
                      {awaiting.length > 0 && (
                        <Checkbox
                          aria-label={label('selectAll')}
                          checked={allPicked}
                          onChange={(event) =>
                            setSelected(event.currentTarget.checked ? awaiting : [])
                          }
                        />
                      )}
                    </Table.Th>
                  )}
                  {[
                    'number',
                    'type',
                    'status',
                    'project',
                    'customer',
                    'office',
                    'responsible',
                    'created',
                  ].map((name) => (
                    <Table.Th key={name}>{label(name)}</Table.Th>
                  ))}
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {data.results.map((row) => (
                  <ReportRowView
                    key={row.id}
                    row={row}
                    withSelect={bulk}
                    selectable={row.status === 7}
                    selected={selected.includes(row.id)}
                    onSelect={(checked) => toggle(row.id, checked)}
                  />
                ))}
              </Table.Tbody>
            </Table>
          )}
        </div>
      )}
      {data && (data.next || data.previous) && (
        <PageControls
          page={state.page}
          count={data.count}
          hasPrevious={Boolean(data.previous)}
          hasNext={Boolean(data.next)}
          onChange={state.setPage}
        />
      )}
    </div>
  );
}
