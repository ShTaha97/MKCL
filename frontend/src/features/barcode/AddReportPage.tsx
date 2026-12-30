// Add a report (spec §4.4): the type suggests the next number (editable), a customer is
// picked or added, then one of their projects (picked for you when there is only one).
// The office starts as the project's (D-117 §5); responsible and approver are optional
// section members (D-118 §6). Every new report starts in status 1.
import { Alert, Button, Group, Select, Stack, TextInput } from '@mantine/core';
import { useQuery } from '@tanstack/react-query';
import { useState, type SyntheticEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';

import {
  useBarcodeReportsCreate,
  useBarcodeReportsNextNumber,
  useBarcodeTypesList,
} from '@/api/generated/barcode/barcode';
import { masterProjectsList } from '@/api/generated/master/master';
import adminClasses from '@/features/admin/admin.module.css';
import { PersonSelect } from '@/features/barcode/PersonSelect';
import { BARCODE_ROUTES, reportPath, useRefreshBarcode } from '@/features/barcode/shared';
import { CustomerForm } from '@/features/master/customers/CustomerForm';
import { ProjectForm } from '@/features/master/projects/ProjectForm';
import { RecordPicker, type PickedRecord } from '@/features/master/RecordPicker';
import { useCan } from '@/features/master/shared';
import { errorMessage, fieldErrors } from '@/i18n/errors';

const FIELDS = ['number', 'type', 'project', 'office', 'responsible', 'approver'];

function officeOf(project: PickedRecord | null): PickedRecord | null {
  return project?.office ? { id: project.office.id, label: project.office.name } : null;
}

/** The customer's only project, if they have exactly one. */
function useOnlyProject(customer: number | null): PickedRecord | null {
  const { data } = useQuery({
    queryKey: ['barcode-only-project', customer],
    queryFn: () => masterProjectsList({ customer: customer ?? 0 }),
    enabled: customer !== null,
  });
  const only = data?.results.length === 1 ? data.results[0] : undefined;
  return only ? { id: only.id, label: only.name, office: only.office } : null;
}

export function AddReportPage() {
  const { t } = useTranslation();
  const can = useCan();
  const navigate = useNavigate();
  const refresh = useRefreshBarcode();
  const { data: types } = useBarcodeTypesList();
  const [type, setType] = useState<number | null>(null);
  const [number, setNumber] = useState('');
  const [numberTyped, setNumberTyped] = useState(false);
  const [customer, setCustomer] = useState<PickedRecord | null>(null);
  const [project, setProject] = useState<PickedRecord | null>(null);
  const [office, setOffice] = useState<PickedRecord | null>(null);
  const [responsible, setResponsible] = useState<number | null>(null);
  const [approver, setApprover] = useState<number | null>(null);
  const [adding, setAdding] = useState<'customer' | 'project' | null>(null);
  const label = (name: string) => t(`barcode.add.${name}`);

  const suggestion = useBarcodeReportsNextNumber(
    { type: type ?? 0 },
    { query: { enabled: type !== null, staleTime: 0 } },
  );
  const suggested = suggestion.data?.next ?? '';
  // The suggestion fills the box until the person types their own number.
  const [applied, setApplied] = useState('');
  const offer = suggestion.data && type !== null ? `${String(type)}:${suggested}` : '';
  if (!numberTyped && offer !== '' && offer !== applied) {
    setApplied(offer);
    setNumber(suggested);
  }

  const pickProject = (picked: PickedRecord | null) => {
    setProject(picked);
    setOffice(officeOf(picked));
  };
  const only = useOnlyProject(customer?.id ?? null);
  const [offered, setOffered] = useState<number | null>(null);
  // Picked once per customer: clearing it afterwards is the person's choice.
  if (only && project === null && offered !== only.id) {
    setOffered(only.id);
    setProject(only);
    setOffice(officeOf(only));
  }

  const create = useBarcodeReportsCreate({
    mutation: {
      onSuccess: async (report) => {
        await refresh(report);
        void navigate(reportPath(report.id));
      },
    },
  });
  const errors = fieldErrors(create.error);
  const elsewhere = Object.entries(errors)
    .filter(([name]) => !FIELDS.includes(name))
    .flatMap(([, messages]) => messages);
  const shownBelow = Object.keys(errors).length > elsewhere.length;
  const error = (name: string) => errors[name]?.join(' ');

  const submit = (event: SyntheticEvent) => {
    event.preventDefault();
    if (create.isPending) return;
    // Missing choices are named by the server, under their own fields.
    const data = {
      number: number.trim(),
      type,
      project: project?.id ?? null,
      office: office?.id ?? null,
      responsible,
      approver,
    };
    create.mutate({ data: data as Parameters<typeof create.mutate>[0]['data'] });
  };

  return (
    <div className={adminClasses.page}>
      <Link to={BARCODE_ROUTES.reports} className={adminClasses.link}>
        {t('barcode.report.back')}
      </Link>
      <form onSubmit={submit} noValidate className={adminClasses.sheet}>
        <Stack gap="sm" className={adminClasses.section} maw={640}>
          {Boolean(create.error) && (elsewhere.length > 0 || !shownBelow) && (
            <Alert color="clay" variant="light">
              {elsewhere.length > 0 ? elsewhere.join(' ') : errorMessage(create.error)}
            </Alert>
          )}
          <Select
            label={label('type')}
            aria-required
            searchable
            data={(types ?? [])
              .filter((item) => !item.is_archived)
              .map((item) => ({ value: String(item.id), label: `${item.name} (${item.code})` }))}
            value={type === null ? null : String(type)}
            error={error('type')}
            onChange={(value) => {
              setType(value === null ? null : Number(value));
              setNumberTyped(false);
            }}
            comboboxProps={{ hideDetached: false }}
          />
          <TextInput
            label={label('number')}
            description={
              type !== null && suggestion.data && !suggested ? label('noSuggestion') : undefined
            }
            aria-required
            dir="ltr"
            autoComplete="off"
            value={number}
            error={error('number')}
            onChange={(event) => {
              setNumber(event.currentTarget.value);
              setNumberTyped(true);
            }}
          />
          <Group align="flex-end" gap="sm" wrap="nowrap">
            <div style={{ flex: 1 }}>
              <RecordPicker
                kind="customers"
                label={label('customer')}
                value={customer}
                onChange={(picked) => {
                  setCustomer(picked);
                  pickProject(null);
                }}
              />
            </div>
            {can('master.customer.create') && (
              <Button variant="default" mih={44} onClick={() => setAdding('customer')}>
                {label('newCustomer')}
              </Button>
            )}
          </Group>
          <Group align="flex-end" gap="sm" wrap="nowrap">
            <div style={{ flex: 1 }}>
              <RecordPicker
                kind="projects"
                label={label('project')}
                value={project}
                onChange={pickProject}
                filter={customer ? { customer: customer.id } : {}}
                error={error('project')}
                required
              />
            </div>
            <Button variant="default" mih={44} onClick={() => setAdding('project')}>
              {label('newProject')}
            </Button>
          </Group>
          <RecordPicker
            kind="offices"
            label={label('office')}
            description={label('officeHint')}
            value={office}
            onChange={setOffice}
            error={error('office')}
          />
          <PersonSelect
            label={label('responsible')}
            value={responsible}
            onChange={setResponsible}
            error={error('responsible')}
          />
          <PersonSelect
            label={label('approver')}
            value={approver}
            onChange={setApprover}
            error={error('approver')}
          />
          <Group justify="flex-end">
            <Button component={Link} to={BARCODE_ROUTES.reports} variant="default" mih={44}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" mih={44} loading={create.isPending}>
              {label('submit')}
            </Button>
          </Group>
        </Stack>
      </form>
      {adding === 'customer' && (
        <CustomerForm
          onClose={() => setAdding(null)}
          onCreated={(created) => {
            setCustomer({ id: created.id, label: `${created.name} (${created.code})` });
            pickProject(null);
          }}
        />
      )}
      {adding === 'project' && (
        <ProjectForm
          {...(customer && { customer })}
          onClose={() => setAdding(null)}
          onCreated={(created) => {
            if (!customer || customer.id !== created.customer.id) {
              setCustomer({
                id: created.customer.id,
                label: `${created.customer.name} (${created.customer.code})`,
              });
            }
            pickProject({ id: created.id, label: created.name, office: created.office });
          }}
        />
      )}
    </div>
  );
}
