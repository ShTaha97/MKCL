// One engineering office and its projects.
import { Button } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate, useParams } from 'react-router';

import {
  masterOfficesArchive,
  masterOfficesDestroy,
  masterOfficesRestore,
  useMasterOfficesRetrieve,
} from '@/api/generated/master/master';
import type { Office } from '@/api/generated/model';
import classes from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { DetailHeader, Facts, LinkedProjects } from '@/features/master/Detail';
import { OfficeForm } from '@/features/master/offices/OfficeForm';
import { RecordActions } from '@/features/master/RecordActions';
import { ROUTES, useCan } from '@/features/master/shared';

function OfficeSheet({ office }: { office: Office }) {
  const { t } = useTranslation();
  const can = useCan();
  const navigate = useNavigate();
  const [message, setMessage] = useState('');
  const [editing, setEditing] = useState(false);
  const label = (name: string) => t(`master.offices.${name}`);

  return (
    <div className={classes.sheet}>
      <DetailHeader
        title={office.name}
        archived={office.is_archived}
        message={message}
        actions={
          can('master.office.manage') && (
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
              <RecordActions
                archived={office.is_archived}
                run={{
                  archive: () => masterOfficesArchive(office.id),
                  restore: () => masterOfficesRestore(office.id),
                  delete: () => masterOfficesDestroy(office.id),
                }}
                onDeleted={() => void navigate(ROUTES.offices)}
                onDone={setMessage}
              />
            </>
          )
        }
      >
        <Facts
          items={[
            { label: label('cr'), value: office.cr, ltr: true },
            { label: label('contact'), value: office.contact },
            { label: label('phone'), value: office.phone, ltr: true },
            { label: label('email'), value: office.email, ltr: true },
          ]}
        />
      </DetailHeader>
      <LinkedProjects filter={{ office: office.id }} />
      {editing && (
        <OfficeForm
          office={office}
          onClose={() => setEditing(false)}
          onSaved={() => setMessage(t('master.saved'))}
        />
      )}
    </div>
  );
}

export function OfficePage() {
  const { t } = useTranslation();
  const id = Number(useParams().id);
  const { data, error } = useMasterOfficesRetrieve(id);

  return (
    <div className={classes.page}>
      <Link to={ROUTES.offices} className={classes.link}>
        {t('master.offices.back')}
      </Link>
      {data ? <OfficeSheet key={data.id} office={data} /> : <QueryPending error={error} />}
    </div>
  );
}
