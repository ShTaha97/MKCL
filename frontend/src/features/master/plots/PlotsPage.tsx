// The plot register (D-086, D-092): search by plan, plot, district or owner; filter by approval.
import { Badge, SegmentedControl } from '@mantine/core';
import { keepPreviousData } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { useMasterPlotsList } from '@/api/generated/master/master';
import type { Plot } from '@/api/generated/model';
import classes from '@/features/admin/admin.module.css';
import { RecordLink } from '@/features/master/Detail';
import { useListState } from '@/features/master/listState';
import { MasterList, type Column } from '@/features/master/MasterList';
import { PlotForm } from '@/features/master/plots/PlotForm';
import { recordPath, useCan } from '@/features/master/shared';

type Approval = 'all' | 'true' | 'false';

export function ApprovalBadge({ plot }: { plot: Plot }) {
  const { t } = useTranslation();
  return plot.approved_at ? (
    <Badge color="green" variant="light" tt="none">
      {t('master.plots.approved')}
    </Badge>
  ) : (
    <Badge color="sand" variant="light" tt="none">
      {t('master.plots.notApproved')}
    </Badge>
  );
}

export function PlotsPage() {
  const { t } = useTranslation();
  const can = useCan();
  const state = useListState();
  const [approval, setApproval] = useState<Approval>('all');
  const [adding, setAdding] = useState(false);
  const { data, error } = useMasterPlotsList(
    { ...state.params, ...(approval !== 'all' && { approved: approval }) },
    { query: { placeholderData: keepPreviousData } },
  );
  const label = (name: string) => t(`master.plots.${name}`);

  const columns: Column<Plot>[] = [
    {
      key: 'plot',
      label: label('plot'),
      primary: true,
      render: (row) => (
        <RecordLink to={recordPath('plots', row.id)}>
          {`${label('plan')} ${row.plan} · ${label('plotNumber')} ${row.plot_number}`}
        </RecordLink>
      ),
    },
    { key: 'city', label: label('city'), render: (row) => row.city },
    { key: 'district', label: label('district'), render: (row) => row.district },
    {
      key: 'owner',
      label: label('owner'),
      render: (row) => row.owners.find((owner) => owner.is_current)?.name ?? '',
    },
    { key: 'approval', label: label('approval'), render: (row) => <ApprovalBadge plot={row} /> },
  ];

  return (
    <>
      <MasterList
        state={state}
        searchHint={label('searchHint')}
        filters={
          <SegmentedControl
            aria-label={label('approval')}
            className={classes.segments}
            value={approval}
            onChange={(value) => {
              setApproval(value);
              state.restart();
            }}
            data={[
              { value: 'all', label: label('allApproval') },
              { value: 'true', label: label('approved') },
              { value: 'false', label: label('notApproved') },
            ]}
          />
        }
        filtered={approval !== 'all'}
        data={data}
        error={error}
        columns={columns}
        emptyTitle={label('empty')}
        emptyInvite={label('emptyInvite')}
        onAdd={can('master.plot.edit') ? () => setAdding(true) : undefined}
        addLabel={label('add')}
      />
      {adding && <PlotForm onClose={() => setAdding(false)} />}
    </>
  );
}
