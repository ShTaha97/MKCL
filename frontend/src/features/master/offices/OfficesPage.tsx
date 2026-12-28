// Engineering offices (D-084): on projects, and a customer's usual office.
import { keepPreviousData } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { useMasterOfficesList } from '@/api/generated/master/master';
import type { Office } from '@/api/generated/model';
import { RecordLink } from '@/features/master/Detail';
import { useListState } from '@/features/master/listState';
import { MasterList, type Column } from '@/features/master/MasterList';
import { OfficeForm } from '@/features/master/offices/OfficeForm';
import { recordPath, useCan } from '@/features/master/shared';

export function OfficesPage() {
  const { t } = useTranslation();
  const can = useCan();
  const state = useListState();
  const [adding, setAdding] = useState(false);
  const { data, error } = useMasterOfficesList(state.params, {
    query: { placeholderData: keepPreviousData },
  });
  const label = (name: string) => t(`master.offices.${name}`);
  const ltr = (value: string) => (
    <bdi dir="ltr" className="num">
      {value}
    </bdi>
  );

  const columns: Column<Office>[] = [
    {
      key: 'name',
      label: label('name'),
      primary: true,
      render: (row) => <RecordLink to={recordPath('offices', row.id)}>{row.name}</RecordLink>,
    },
    { key: 'cr', label: label('cr'), render: (row) => ltr(row.cr) },
    { key: 'contact', label: label('contact'), render: (row) => row.contact },
    { key: 'phone', label: label('phone'), render: (row) => ltr(row.phone) },
  ];

  return (
    <>
      <MasterList
        state={state}
        searchHint={label('name')}
        data={data}
        error={error}
        columns={columns}
        emptyTitle={label('empty')}
        emptyInvite={label('emptyInvite')}
        onAdd={can('master.office.manage') ? () => setAdding(true) : undefined}
        addLabel={label('add')}
      />
      {adding && <OfficeForm onClose={() => setAdding(false)} />}
    </>
  );
}
