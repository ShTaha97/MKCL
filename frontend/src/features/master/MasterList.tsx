// The list screens' frame: search, filters, a table that turns into cards under 700px
// (D-031), an empty state and paging. Same look as the admin lists.
import { Button, SegmentedControl, Stack, Table, Text, TextInput } from '@mantine/core';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

import classes from '@/features/admin/admin.module.css';
import { PageControls } from '@/features/admin/PageControls';
import { QueryPending } from '@/features/admin/QueryPending';
import type { ListState } from '@/features/master/listState';

export interface Column<T> {
  key: string;
  label: string;
  render: (row: T) => ReactNode;
  /** The row's name: no label in card form. */
  primary?: boolean;
}

interface Page<T> {
  count: number;
  next?: string | null;
  previous?: string | null;
  results: T[];
}

interface MasterListProps<T extends { id: number }> {
  state: ListState;
  searchHint: string;
  /** Filters besides the search and the archived switch. */
  filters?: ReactNode;
  /** Buttons at the end of the toolbar. */
  actions?: ReactNode;
  /** True when one of `filters` narrows the list. */
  filtered?: boolean;
  data: Page<T> | undefined;
  error: unknown;
  columns: Column<T>[];
  emptyTitle: string;
  emptyInvite: string;
  /** Offered when the list is empty; left out for people who may not add. */
  onAdd?: (() => void) | undefined;
  addLabel: string;
}

export function MasterList<T extends { id: number }>({
  state,
  searchHint,
  filters,
  actions,
  filtered = false,
  data,
  error,
  columns,
  emptyTitle,
  emptyInvite,
  onAdd,
  addLabel,
}: MasterListProps<T>) {
  const { t } = useTranslation();

  const empty =
    state.narrowed || filtered ? (
      <Text c="dimmed" p="lg">
        {t('master.noResults')}
      </Text>
    ) : (
      <Stack p="lg" gap="xs" align="flex-start">
        <Text fw={600}>{emptyTitle}</Text>
        {onAdd && (
          <>
            <Text c="dimmed">{emptyInvite}</Text>
            <Button mih={44} onClick={onAdd}>
              {addLabel}
            </Button>
          </>
        )}
      </Stack>
    );

  return (
    <div className={classes.page}>
      <div className={classes.toolbar}>
        <TextInput
          type="search"
          label={t('master.search')}
          placeholder={searchHint}
          value={state.search}
          className={classes.search}
          onChange={(event) => state.setSearch(event.currentTarget.value)}
        />
        {filters}
        <SegmentedControl
          aria-label={t('master.state')}
          className={classes.segments}
          value={state.archived ? 'archived' : 'current'}
          onChange={(value) => state.setArchived(value === 'archived')}
          data={[
            { value: 'current', label: t('master.current') },
            { value: 'archived', label: t('master.archivedList') },
          ]}
        />
        <div className={`${classes.end ?? ''} ${classes.tags ?? ''}`}>
          {actions}
          {onAdd && (
            <Button mih={44} onClick={onAdd}>
              {addLabel}
            </Button>
          )}
        </div>
      </div>

      {Boolean(error) && data && <QueryPending error={error} />}
      {!data ? (
        <QueryPending error={error} />
      ) : (
        <div className={classes.sheet}>
          {data.results.length === 0 ? (
            empty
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
