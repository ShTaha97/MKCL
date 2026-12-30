// Customers (D-082..D-085, D-101..D-103): search by name, code or mobile; filter by kind.
import { Button, Select } from '@mantine/core';
import { keepPreviousData } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { useMasterCustomersList } from '@/api/generated/master/master';
import { CustomerKindEnum, type Customer } from '@/api/generated/model';
import { CustomerForm } from '@/features/master/customers/CustomerForm';
import { FindByIdDialog } from '@/features/master/customers/FindByIdDialog';
import { RecordLink } from '@/features/master/Detail';
import { useListState } from '@/features/master/listState';
import { MasterList, type Column } from '@/features/master/MasterList';
import { recordPath, useCan } from '@/features/master/shared';

type Kind = (typeof CustomerKindEnum)[keyof typeof CustomerKindEnum];

export function CustomersPage() {
  const { t } = useTranslation();
  const can = useCan();
  const state = useListState();
  const [kind, setKind] = useState<Kind | null>(null);
  const [open, setOpen] = useState<'add' | 'find' | null>(null);

  const { data, error } = useMasterCustomersList(
    { ...state.params, ...(kind && { kind }) },
    { query: { placeholderData: keepPreviousData } },
  );

  const columns: Column<Customer>[] = [
    {
      key: 'name',
      label: t('master.customers.name'),
      primary: true,
      render: (row) => <RecordLink to={recordPath('customers', row.id)}>{row.name}</RecordLink>,
    },
    {
      key: 'code',
      label: t('master.customers.code'),
      render: (row) => (
        <bdi dir="ltr" className="num">
          {row.code}
        </bdi>
      ),
    },
    {
      key: 'kind',
      label: t('master.customers.kind'),
      render: (row) => t(`master.customers.kinds.${row.kind}`),
    },
    {
      key: 'mobile',
      label: t('master.customers.mobile'),
      render: (row) => (
        <bdi dir="ltr" className="num">
          {row.mobile}
        </bdi>
      ),
    },
    {
      key: 'office',
      label: t('master.customers.usualOffice'),
      render: (row) => row.usual_office?.name ?? '',
    },
  ];

  return (
    <>
      <MasterList
        state={state}
        searchHint={t('master.customers.searchHint')}
        filters={
          <Select
            comboboxProps={{ hideDetached: false }}
            label={t('master.customers.kind')}
            placeholder={t('master.customers.allKinds')}
            clearable
            value={kind}
            w={180}
            data={Object.values(CustomerKindEnum).map((value) => ({
              value,
              label: t(`master.customers.kinds.${value}`),
            }))}
            onChange={(value) => {
              setKind(value);
              state.restart();
            }}
          />
        }
        filtered={kind !== null}
        actions={
          can('master.customer.view_ids') && (
            <Button variant="default" mih={44} onClick={() => setOpen('find')}>
              {t('master.customers.findById')}
            </Button>
          )
        }
        data={data}
        error={error}
        columns={columns}
        emptyTitle={t('master.customers.empty')}
        emptyInvite={t('master.customers.emptyInvite')}
        onAdd={can('master.customer.create') ? () => setOpen('add') : undefined}
        addLabel={t('master.customers.add')}
      />
      {open === 'add' && <CustomerForm onClose={() => setOpen(null)} />}
      {open === 'find' && <FindByIdDialog onClose={() => setOpen(null)} />}
    </>
  );
}
