// The report's edit panel (spec §4.2): number, type, project and office (`flags.edit`),
// and the people (`flags.editppl`). Only what changed is sent.
import { Select, TextInput } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  useBarcodeReportsPartialUpdate,
  useBarcodeReportsPeople,
  useBarcodeTypesList,
} from '@/api/generated/barcode/barcode';
import type { PatchedReportEditRequest, Report } from '@/api/generated/model';
import { PersonSelect } from '@/features/barcode/PersonSelect';
import { useRefreshBarcode } from '@/features/barcode/shared';
import { FormDialog } from '@/features/master/FormDialog';
import { RecordPicker, type PickedRecord } from '@/features/master/RecordPicker';
import { fieldErrors } from '@/i18n/errors';

interface FormProps {
  report: Report;
  onClose: () => void;
  onSaved: () => void;
}

export function ReportEditForm({ report, onClose, onSaved }: FormProps) {
  const { t } = useTranslation();
  const refresh = useRefreshBarcode();
  const { data: types } = useBarcodeTypesList();
  const [number, setNumber] = useState(report.number);
  const [type, setType] = useState<number>(report.type.id);
  const [project, setProject] = useState<PickedRecord | null>(
    report.project ? { id: report.project.id, label: report.project.name } : null,
  );
  const [office, setOffice] = useState<PickedRecord | null>(
    report.office ? { id: report.office.id, label: report.office.name } : null,
  );
  const [officeChosen, setOfficeChosen] = useState(false);
  const update = useBarcodeReportsPartialUpdate({
    mutation: {
      onSuccess: async (updated) => {
        await refresh(updated);
        onSaved();
        onClose();
      },
    },
  });
  const errors = fieldErrors(update.error);
  const label = (name: string) => t(`barcode.add.${name}`);

  const submit = () => {
    const data: PatchedReportEditRequest = {};
    if (number.trim() !== report.number) data.number = number.trim();
    if (type !== report.type.id) data.type = type;
    if (project && project.id !== report.project?.id) data.project = project.id;
    // Left out with a new project, the office follows it (D-118 §5).
    if (officeChosen && (office?.id ?? null) !== (report.office?.id ?? null))
      data.office = office?.id ?? null;
    update.mutate({ id: report.id, data });
  };

  const typeOptions = (types ?? [])
    .filter((item) => !item.is_archived || item.id === report.type.id)
    .map((item) => ({ value: String(item.id), label: `${item.name} (${item.code})` }));
  if (!typeOptions.some((option) => option.value === String(report.type.id))) {
    typeOptions.unshift({ value: String(report.type.id), label: report.type.name });
  }

  return (
    <FormDialog
      title={t('barcode.report.editTitle')}
      submitLabel={t('master.save')}
      pending={update.isPending}
      error={update.error}
      fields={['number', 'type', 'project', 'office']}
      onSubmit={submit}
      onClose={onClose}
    >
      <TextInput
        label={label('number')}
        dir="ltr"
        aria-required
        autoComplete="off"
        value={number}
        error={errors.number?.join(' ')}
        onChange={(event) => setNumber(event.currentTarget.value)}
      />
      <Select
        label={label('type')}
        aria-required
        data={typeOptions}
        value={String(type)}
        allowDeselect={false}
        error={errors.type?.join(' ')}
        onChange={(value) => value !== null && setType(Number(value))}
        comboboxProps={{ hideDetached: false }}
      />
      <RecordPicker
        kind="projects"
        label={label('project')}
        value={project}
        onChange={setProject}
        error={errors.project?.join(' ')}
        required
      />
      <RecordPicker
        kind="offices"
        label={label('office')}
        description={t('barcode.report.officeFollows')}
        value={office}
        onChange={(picked) => {
          setOffice(picked);
          setOfficeChosen(true);
        }}
        error={errors.office?.join(' ')}
      />
    </FormDialog>
  );
}

export function PeopleForm({ report, onClose, onSaved }: FormProps) {
  const { t } = useTranslation();
  const refresh = useRefreshBarcode();
  const [responsible, setResponsible] = useState(report.responsible?.id ?? null);
  const [approver, setApprover] = useState(report.approver?.id ?? null);
  const update = useBarcodeReportsPeople({
    mutation: {
      onSuccess: async (updated) => {
        await refresh(updated);
        onSaved();
        onClose();
      },
    },
  });
  const errors = fieldErrors(update.error);

  const submit = () => {
    update.mutate({
      id: report.id,
      data: {
        ...(responsible !== (report.responsible?.id ?? null) && { responsible }),
        ...(approver !== (report.approver?.id ?? null) && { approver }),
      },
    });
  };

  return (
    <FormDialog
      title={t('barcode.report.peopleTitle')}
      submitLabel={t('master.save')}
      pending={update.isPending}
      error={update.error}
      fields={['responsible', 'approver']}
      onSubmit={submit}
      onClose={onClose}
    >
      <PersonSelect
        label={t('barcode.add.responsible')}
        value={responsible}
        current={report.responsible}
        onChange={setResponsible}
        error={errors.responsible?.join(' ')}
      />
      <PersonSelect
        label={t('barcode.add.approver')}
        value={approver}
        current={report.approver}
        onChange={setApprover}
        error={errors.approver?.join(' ')}
      />
    </FormDialog>
  );
}
