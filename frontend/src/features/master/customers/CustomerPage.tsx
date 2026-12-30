// One customer: details, the masked ID with "show" (D-102), projects, and actions.
import { Button, Group } from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate, useParams } from 'react-router';

import {
  masterCustomersArchive,
  masterCustomersDestroy,
  masterCustomersIdNumber,
  masterCustomersRestore,
  useMasterCustomersRetrieve,
} from '@/api/generated/master/master';
import type { Customer } from '@/api/generated/model';
import classes from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { CustomerForm } from '@/features/master/customers/CustomerForm';
import { DetailHeader, Facts, LinkedProjects, RecordLink } from '@/features/master/Detail';
import { ProjectForm } from '@/features/master/projects/ProjectForm';
import { RecordActions } from '@/features/master/RecordActions';
import { recordPath, ROUTES, useCan } from '@/features/master/shared';
import { errorMessage } from '@/i18n/errors';
import { formatDateTime } from '@/i18n/format';

function IdNumber({ customer }: { customer: Customer }) {
  const { t } = useTranslation();
  const can = useCan();
  // gcTime 0: the full number must not stay in the cache.
  const reveal = useMutation({
    mutationFn: () => masterCustomersIdNumber(customer.id),
    gcTime: 0,
  });

  if (!customer.id_masked) return t('master.none');

  return (
    <Group gap="xs" wrap="nowrap" component="span">
      <bdi dir="ltr" className="num">
        {reveal.data?.id_number ?? customer.id_masked}
      </bdi>
      {can('master.customer.view_ids') &&
        (reveal.data ? (
          <Button variant="subtle" size="compact-sm" mih={44} onClick={() => reveal.reset()}>
            {t('master.customers.hideId')}
          </Button>
        ) : (
          <Button
            variant="subtle"
            size="compact-sm"
            mih={44}
            loading={reveal.isPending}
            onClick={() => reveal.mutate()}
          >
            {t('master.customers.showId')}
          </Button>
        ))}
      {reveal.error && <span role="alert">{errorMessage(reveal.error)}</span>}
    </Group>
  );
}

function CustomerSheet({ customer }: { customer: Customer }) {
  const { t } = useTranslation();
  const can = useCan();
  const navigate = useNavigate();
  const [message, setMessage] = useState('');
  const [open, setOpen] = useState<'edit' | 'project' | null>(null);
  const label = (name: string) => t(`master.customers.${name}`);
  const editable = can('master.customer.edit');

  return (
    <div className={classes.sheet}>
      <DetailHeader
        title={customer.name}
        code={customer.code}
        archived={customer.is_archived}
        message={message}
        actions={
          editable && (
            <>
              <Button
                mih={44}
                onClick={() => {
                  setMessage('');
                  setOpen('edit');
                }}
              >
                {t('master.edit')}
              </Button>
              <RecordActions
                archived={customer.is_archived}
                run={{
                  archive: () => masterCustomersArchive(customer.id),
                  restore: () => masterCustomersRestore(customer.id),
                  delete: () => masterCustomersDestroy(customer.id),
                }}
                onDeleted={() => void navigate(ROUTES.customers)}
                onDone={setMessage}
              />
            </>
          )
        }
      >
        <Facts
          items={[
            { label: label('kind'), value: label(`kinds.${customer.kind}`) },
            { label: label('idNumber'), value: <IdNumber customer={customer} /> },
            { label: label('mobile'), value: customer.mobile, ltr: true },
            { label: label('mobile2'), value: customer.mobile2, ltr: true },
            { label: label('email'), value: customer.email, ltr: true },
            {
              label: label('usualOffice'),
              value: customer.usual_office && (
                <RecordLink to={recordPath('offices', customer.usual_office.id)}>
                  {customer.usual_office.name}
                </RecordLink>
              ),
            },
            {
              label: t('master.createdAt'),
              value: formatDateTime(new Date(customer.created_at)),
              ltr: true,
            },
          ]}
        />
        {customer.notes && <p>{customer.notes}</p>}
      </DetailHeader>
      <LinkedProjects
        filter={{ customer: customer.id }}
        onAdd={customer.is_archived ? undefined : () => setOpen('project')}
      />
      {open === 'edit' && (
        <CustomerForm
          customer={customer}
          onClose={() => setOpen(null)}
          onSaved={() => setMessage(t('master.saved'))}
        />
      )}
      {open === 'project' && (
        <ProjectForm
          customer={{ id: customer.id, label: `${customer.name} (${customer.code})` }}
          onClose={() => setOpen(null)}
        />
      )}
    </div>
  );
}

export function CustomerPage() {
  const { t } = useTranslation();
  const id = Number(useParams().id);
  const { data, error } = useMasterCustomersRetrieve(id);

  return (
    <div className={classes.page}>
      <Link to={ROUTES.customers} className={classes.link}>
        {t('master.customers.back')}
      </Link>
      {data ? <CustomerSheet key={data.id} customer={data} /> : <QueryPending error={error} />}
    </div>
  );
}
