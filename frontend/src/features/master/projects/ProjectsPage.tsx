// Projects (D-088): anyone in a section adds and edits them (D-097).
import { keepPreviousData } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { useMasterProjectsList } from '@/api/generated/master/master';
import type { Project } from '@/api/generated/model';
import { RecordLink } from '@/features/master/Detail';
import { useListState } from '@/features/master/listState';
import { MasterList, type Column } from '@/features/master/MasterList';
import { ProjectForm } from '@/features/master/projects/ProjectForm';
import { recordPath } from '@/features/master/shared';

export function ProjectsPage() {
  const { t } = useTranslation();
  const state = useListState();
  const [adding, setAdding] = useState(false);
  const { data, error } = useMasterProjectsList(state.params, {
    query: { placeholderData: keepPreviousData },
  });
  const label = (name: string) => t(`master.projects.${name}`);

  const columns: Column<Project>[] = [
    {
      key: 'name',
      label: label('name'),
      primary: true,
      render: (row) => <RecordLink to={recordPath('projects', row.id)}>{row.name}</RecordLink>,
    },
    { key: 'customer', label: label('customer'), render: (row) => row.customer.name },
    { key: 'office', label: label('office'), render: (row) => row.office?.name ?? '' },
    {
      key: 'plot',
      label: label('plot'),
      render: (row) =>
        row.plot && (
          <bdi dir="ltr" className="num">
            {row.plot.key}
          </bdi>
        ),
    },
    { key: 'district', label: label('district'), render: (row) => row.district },
    {
      key: 'land_number',
      label: label('landNumber'),
      render: (row) =>
        row.land_number && (
          <bdi dir="ltr" className="num">
            {row.land_number}
          </bdi>
        ),
    },
  ];

  return (
    <>
      <MasterList
        state={state}
        searchHint={label('searchHint')}
        data={data}
        error={error}
        columns={columns}
        emptyTitle={label('empty')}
        emptyInvite={label('emptyInvite')}
        onAdd={() => setAdding(true)}
        addLabel={label('add')}
      />
      {adding && <ProjectForm onClose={() => setAdding(false)} />}
    </>
  );
}
