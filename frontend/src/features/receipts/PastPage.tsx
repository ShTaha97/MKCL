// «المشاريع السابقة» (old #rcvold, D-143 #5): summaries of past projects that a request can
// start from. Search by MG digits, «قطعة N», client or district. The distributor
// (`lab.receipts.manage`) adds and edits; registrars and final approvers read.
import { Button, Select, Stack, Table, Text, TextInput, Textarea } from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { keepPreviousData, useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { BaseEnum, PastSummary, PastSummaryRequest } from '@/api/generated/model';
import {
  receiptsPastCreate,
  receiptsPastUpdate,
  useReceiptsPastList,
} from '@/api/generated/receipts/receipts';
import adminClasses from '@/features/admin/admin.module.css';
import { PageControls } from '@/features/admin/PageControls';
import { QueryPending } from '@/features/admin/QueryPending';
import { FormDialog } from '@/features/master/FormDialog';
import { useCan } from '@/features/master/shared';
import { fieldErrors } from '@/i18n/errors';

import classes from './receipts.module.css';
import { BASES, MANAGE, n2, toNumber, useRefreshReceipts } from './shared';

const FIELDS = [
  'mg',
  'client_name',
  'plot_number',
  'plan',
  'district',
  'depth',
  'bearing',
  'street',
] as const;
type Values = Record<(typeof FIELDS)[number] | 'note', string> & { base: BaseEnum };

function valuesOf(row: PastSummary | null): Values {
  return {
    mg: row?.mg ?? '',
    client_name: row?.client_name ?? '',
    plot_number: row?.plot_number ?? '',
    plan: row?.plan ?? '',
    district: row?.district ?? '',
    depth: row?.depth ?? '',
    bearing: row?.bearing ?? '',
    street: row?.street ?? '',
    note: row?.note ?? '',
    base: row?.base ?? 'soil',
  };
}

const LTR = new Set(['mg', 'plot_number', 'plan', 'depth', 'bearing']);

function PastDialog({
  row,
  onDone,
  onClose,
}: {
  row: PastSummary | null;
  onDone: (message: string) => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const [values, setValues] = useState<Values>(() => valuesOf(row));
  const label = (name: string, options: Record<string, unknown> = {}) =>
    t(`receipts.past.${name}`, options);
  const save = useMutation({
    mutationFn: () => {
      const body: PastSummaryRequest = {
        ...values,
        depth: String(toNumber(values.depth) ?? values.depth),
        bearing: String(toNumber(values.bearing) ?? values.bearing),
      };
      return row ? receiptsPastUpdate(row.id, body) : receiptsPastCreate(body);
    },
    onSuccess: (saved) => {
      onDone(label('saved', { mg: saved.mg }));
      onClose();
    },
  });
  const errors = fieldErrors(save.error);

  return (
    <FormDialog
      title={row ? label('editTitle', { mg: row.mg }) : label('addTitle')}
      submitLabel={label('submit')}
      pending={save.isPending}
      error={save.error}
      fields={[...FIELDS, 'note', 'base']}
      onSubmit={() => save.mutate()}
      onClose={onClose}
    >
      <div className={adminClasses.grid}>
        {FIELDS.map((name) => (
          <TextInput
            key={name}
            label={label(`fields.${name}`)}
            aria-required={
              name === 'mg' || name === 'client_name' || name === 'depth' || name === 'bearing'
                ? true
                : undefined
            }
            dir={LTR.has(name) ? 'ltr' : undefined}
            inputMode={name === 'depth' || name === 'bearing' ? 'decimal' : undefined}
            value={values[name]}
            error={errors[name]?.join(' ')}
            onChange={(event) => {
              const { value } = event.currentTarget;
              setValues((old) => ({ ...old, [name]: value }));
            }}
          />
        ))}
        <Select
          label={label('fields.base')}
          allowDeselect={false}
          value={values.base}
          data={BASES.map((value) => ({ value, label: t(`receipts.bases.${value}`) }))}
          onChange={(value) => {
            if (value === 'soil' || value === 'rock') setValues((old) => ({ ...old, base: value }));
          }}
          comboboxProps={{ hideDetached: false }}
        />
      </div>
      <Textarea
        label={label('fields.note')}
        autosize
        minRows={2}
        value={values.note}
        error={errors.note?.join(' ')}
        onChange={(event) => {
          const { value } = event.currentTarget;
          setValues((old) => ({ ...old, note: value }));
        }}
      />
    </FormDialog>
  );
}

export function PastPage() {
  const { t } = useTranslation();
  const can = useCan();
  const refresh = useRefreshReceipts();
  const [search, setSearch] = useState('');
  const [q] = useDebouncedValue(search.trim(), 300);
  const [page, setPage] = useState(1);
  const [message, setMessage] = useState('');
  const [editing, setEditing] = useState<PastSummary | 'new' | null>(null);
  const { data, error } = useReceiptsPastList(
    { ...(q && { q }), ...(page > 1 && { page }) },
    { query: { placeholderData: keepPreviousData } },
  );
  const label = (name: string, options: Record<string, unknown> = {}) =>
    t(`receipts.past.${name}`, options);
  const editor = can(MANAGE);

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
            setPage(1);
          }}
        />
        {editor && (
          <div className={adminClasses.end}>
            <Button
              mih={44}
              onClick={() => {
                setMessage('');
                setEditing('new');
              }}
            >
              {label('add')}
            </Button>
          </div>
        )}
      </div>
      <p className={classes.hint}>{label('intro')}</p>
      <Text role="status" c="green" fw={500}>
        {message}
      </Text>
      {!data ? (
        <QueryPending error={error} />
      ) : (
        <div className={adminClasses.sheet}>
          {data.results.length === 0 ? (
            <Stack p="lg" gap="xs" align="flex-start">
              <Text fw={600}>{q ? t('master.noResults') : label('empty')}</Text>
            </Stack>
          ) : (
            <Table className={adminClasses.table}>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>{label('fields.mg')}</Table.Th>
                  <Table.Th>{label('fields.client_name')}</Table.Th>
                  <Table.Th>{label('place')}</Table.Th>
                  <Table.Th>{label('summary')}</Table.Th>
                  {editor && <Table.Th>{label('actions')}</Table.Th>}
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {data.results.map((row) => (
                  <Table.Tr key={row.id}>
                    <Table.Td data-label={label('fields.mg')} className={adminClasses.primary}>
                      <bdi dir="ltr" className="num">
                        {row.mg}
                      </bdi>
                    </Table.Td>
                    <Table.Td data-label={label('fields.client_name')}>
                      <bdi>{row.client_name}</bdi>
                    </Table.Td>
                    <Table.Td data-label={label('place')}>
                      {t('receipts.detail.place', {
                        plot: row.plot_number || '—',
                        plan: row.plan || '—',
                        district: row.district || '—',
                      })}
                    </Table.Td>
                    <Table.Td data-label={label('summary')}>
                      {t('receipts.summaryText', {
                        depth: n2(row.depth),
                        bearing: n2(row.bearing),
                        base: t(`receipts.bases.${row.base ?? 'soil'}`),
                      })}
                    </Table.Td>
                    {editor && (
                      <Table.Td data-label={label('actions')}>
                        <Button
                          variant="subtle"
                          mih={44}
                          aria-label={label('editOf', { mg: row.mg })}
                          onClick={() => {
                            setMessage('');
                            setEditing(row);
                          }}
                        >
                          {label('edit')}
                        </Button>
                      </Table.Td>
                    )}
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
      {editing && (
        <PastDialog
          row={editing === 'new' ? null : editing}
          onDone={(text) => {
            setMessage(text);
            void refresh();
          }}
          onClose={() => setEditing(null)}
        />
      )}
    </div>
  );
}
