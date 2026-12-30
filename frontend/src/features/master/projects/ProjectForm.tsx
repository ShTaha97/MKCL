// Add or edit a project: a customer's job, with its office and plot (D-084, D-088).
// The pickers never offer archived records (D-104).
import { TextInput } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';

import { useMasterProjectsCreate, useMasterProjectsUpdate } from '@/api/generated/master/master';
import type { Project, ProjectWriteRequest } from '@/api/generated/model';
import { FormDialog } from '@/features/master/FormDialog';
import { RecordPicker, type PickedRecord } from '@/features/master/RecordPicker';
import { bindText, changedValues, recordPath, useRefreshMaster } from '@/features/master/shared';
import { fieldErrors } from '@/i18n/errors';

const FIELDS = ['name', 'customer', 'office', 'plot', 'district', 'land_number'] as const;

function picked(record: { id: number; name: string } | null): PickedRecord | null {
  return record ? { id: record.id, label: record.name } : null;
}

interface ProjectFormProps {
  /** Left out to add a new project. */
  project?: Project;
  /** A new project's customer, when added from the customer's page. */
  customer?: PickedRecord;
  onClose: () => void;
  onSaved?: () => void;
  /** After adding: given, the caller takes the new record instead of opening its page. */
  onCreated?: (created: Project) => void;
}

export function ProjectForm({
  project,
  customer: givenCustomer,
  onClose,
  onSaved,
  onCreated,
}: ProjectFormProps) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const refresh = useRefreshMaster();
  const [initial] = useState(() => ({
    name: project?.name ?? '',
    district: project?.district ?? '',
    land_number: project?.land_number ?? '',
  }));
  const [values, setValues] = useState(initial);
  const [customer, setCustomer] = useState<PickedRecord | null>(
    project
      ? { id: project.customer.id, label: `${project.customer.name} (${project.customer.code})` }
      : (givenCustomer ?? null),
  );
  const [office, setOffice] = useState(() => picked(project?.office ?? null));
  const [plot, setPlot] = useState<PickedRecord | null>(
    project?.plot
      ? { id: project.plot.id, label: `${project.plot.key} · ${project.plot.city}` }
      : null,
  );

  const create = useMasterProjectsCreate({
    mutation: {
      onSuccess: async (created) => {
        await refresh();
        onClose();
        if (onCreated) onCreated(created);
        else void navigate(recordPath('projects', created.id));
      },
    },
  });
  const update = useMasterProjectsUpdate({
    mutation: {
      onSuccess: async () => {
        await refresh();
        onSaved?.();
        onClose();
      },
    },
  });
  const mutation = project ? update : create;
  const errors = fieldErrors(mutation.error);
  const text = bindText(values, setValues, errors);
  const label = (name: string) => t(`master.projects.${name}`);

  const submit = () => {
    if (project) {
      const data: Partial<ProjectWriteRequest> = changedValues(values, initial);
      if (customer && customer.id !== project.customer.id) data.customer = customer.id;
      if ((office?.id ?? null) !== (project.office?.id ?? null)) data.office = office?.id ?? null;
      if ((plot?.id ?? null) !== (project.plot?.id ?? null)) data.plot = plot?.id ?? null;
      update.mutate({ id: project.id, data });
      return;
    }
    // The customer is required: the server says so in the field's own words.
    const data = {
      ...values,
      customer: customer?.id ?? null,
      // Left out, the server uses the customer's usual office (D-084).
      ...(office && { office: office.id }),
      plot: plot?.id ?? null,
    };
    create.mutate({ data: data as ProjectWriteRequest });
  };

  return (
    <FormDialog
      title={t(project ? 'master.projects.editTitle' : 'master.projects.add')}
      submitLabel={t(project ? 'master.save' : 'master.projects.create')}
      pending={mutation.isPending}
      error={mutation.error}
      fields={FIELDS}
      onSubmit={submit}
      onClose={onClose}
    >
      <TextInput {...text('name', label('name'))} aria-required autoComplete="off" />
      <RecordPicker
        kind="customers"
        label={label('customer')}
        value={customer}
        onChange={setCustomer}
        error={errors.customer?.join(' ')}
        required
      />
      <RecordPicker
        kind="offices"
        label={label('office')}
        description={project ? undefined : label('officeHint')}
        value={office}
        onChange={setOffice}
        error={errors.office?.join(' ')}
      />
      <RecordPicker
        kind="plots"
        label={label('plot')}
        value={plot}
        onChange={setPlot}
        error={errors.plot?.join(' ')}
      />
      <TextInput {...text('district', label('district'))} autoComplete="off" />
      <TextInput
        {...text('land_number', label('landNumber'))}
        description={label('landNumberHint')}
        dir="ltr"
        autoComplete="off"
      />
    </FormDialog>
  );
}
