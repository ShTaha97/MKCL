// One project: its customer, office and plot (D-088).
import { Button } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate, useParams } from 'react-router';

import {
  masterProjectsArchive,
  masterProjectsDestroy,
  masterProjectsRestore,
  useMasterProjectsRetrieve,
} from '@/api/generated/master/master';
import type { Project } from '@/api/generated/model';
import classes from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { DetailHeader, Facts, RecordLink } from '@/features/master/Detail';
import { ProjectForm } from '@/features/master/projects/ProjectForm';
import { RecordActions } from '@/features/master/RecordActions';
import { recordPath, ROUTES, useCan } from '@/features/master/shared';
import { formatDateTime } from '@/i18n/format';

function ProjectSheet({ project }: { project: Project }) {
  const { t } = useTranslation();
  const can = useCan();
  const navigate = useNavigate();
  const [message, setMessage] = useState('');
  const [editing, setEditing] = useState(false);
  const label = (name: string) => t(`master.projects.${name}`);

  return (
    <div className={classes.sheet}>
      <DetailHeader
        title={project.name}
        archived={project.is_archived}
        message={message}
        actions={
          <>
            <Button
              mih={44}
              onClick={() => {
                setMessage('');
                setEditing(true);
              }}
            >
              {t('master.edit')}
            </Button>
            {can('master.project.delete') && (
              <RecordActions
                archived={project.is_archived}
                run={{
                  archive: () => masterProjectsArchive(project.id),
                  restore: () => masterProjectsRestore(project.id),
                  delete: () => masterProjectsDestroy(project.id),
                }}
                onDeleted={() => void navigate(ROUTES.projects)}
                onDone={setMessage}
              />
            )}
          </>
        }
      >
        <Facts
          items={[
            {
              label: label('customer'),
              value: (
                <RecordLink to={recordPath('customers', project.customer.id)}>
                  {project.customer.name}
                </RecordLink>
              ),
            },
            {
              label: label('office'),
              value: project.office && (
                <RecordLink to={recordPath('offices', project.office.id)}>
                  {project.office.name}
                </RecordLink>
              ),
            },
            {
              label: label('plot'),
              value: project.plot && (
                <RecordLink to={recordPath('plots', project.plot.id)}>
                  {`${project.plot.key} · ${project.plot.city}`}
                </RecordLink>
              ),
            },
            { label: label('district'), value: project.district },
            { label: label('landNumber'), value: project.land_number, ltr: true },
            {
              label: t('master.createdAt'),
              value: formatDateTime(new Date(project.created_at)),
              ltr: true,
            },
          ]}
        />
      </DetailHeader>
      {editing && (
        <ProjectForm
          project={project}
          onClose={() => setEditing(false)}
          onSaved={() => setMessage(t('master.saved'))}
        />
      )}
    </div>
  );
}

export function ProjectPage() {
  const { t } = useTranslation();
  const id = Number(useParams().id);
  const { data, error } = useMasterProjectsRetrieve(id);

  return (
    <div className={classes.page}>
      <Link to={ROUTES.projects} className={classes.link}>
        {t('master.projects.back')}
      </Link>
      {data ? <ProjectSheet key={data.id} project={data} /> : <QueryPending error={error} />}
    </div>
  );
}
