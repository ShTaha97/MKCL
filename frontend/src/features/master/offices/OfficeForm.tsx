// Add or edit an engineering office (needs master.office.manage, D-097).
import { TextInput } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';

import { useMasterOfficesCreate, useMasterOfficesUpdate } from '@/api/generated/master/master';
import type { Office } from '@/api/generated/model';
import { FormDialog } from '@/features/master/FormDialog';
import { bindText, changedValues, recordPath, useRefreshMaster } from '@/features/master/shared';
import { fieldErrors } from '@/i18n/errors';

const FIELDS = ['name', 'cr', 'contact', 'phone', 'email'] as const;

interface OfficeFormProps {
  office?: Office;
  onClose: () => void;
  onSaved?: () => void;
}

export function OfficeForm({ office, onClose, onSaved }: OfficeFormProps) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const refresh = useRefreshMaster();
  const [initial] = useState(() => ({
    name: office?.name ?? '',
    cr: office?.cr ?? '',
    contact: office?.contact ?? '',
    phone: office?.phone ?? '',
    email: office?.email ?? '',
  }));
  const [values, setValues] = useState(initial);

  const create = useMasterOfficesCreate({
    mutation: {
      onSuccess: async (created) => {
        await refresh();
        onClose();
        void navigate(recordPath('offices', created.id));
      },
    },
  });
  const update = useMasterOfficesUpdate({
    mutation: {
      onSuccess: async () => {
        await refresh();
        onSaved?.();
        onClose();
      },
    },
  });
  const mutation = office ? update : create;
  const errors = fieldErrors(mutation.error);
  const text = bindText(values, setValues, errors);
  const label = (name: string) => t(`master.offices.${name}`);

  return (
    <FormDialog
      title={t(office ? 'master.offices.editTitle' : 'master.offices.add')}
      submitLabel={t(office ? 'master.save' : 'master.offices.create')}
      pending={mutation.isPending}
      error={mutation.error}
      fields={FIELDS}
      onSubmit={() => {
        if (office) update.mutate({ id: office.id, data: changedValues(values, initial) });
        else create.mutate({ data: values });
      }}
      onClose={onClose}
    >
      <TextInput {...text('name', label('name'))} aria-required autoComplete="off" />
      <TextInput {...text('cr', label('cr'))} dir="ltr" inputMode="numeric" autoComplete="off" />
      <TextInput {...text('contact', label('contact'))} autoComplete="off" />
      <TextInput {...text('phone', label('phone'))} dir="ltr" inputMode="tel" autoComplete="off" />
      <TextInput {...text('email', label('email'))} dir="ltr" type="email" autoComplete="off" />
    </FormDialog>
  );
}
