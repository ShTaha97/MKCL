// Add or edit a customer. While typing, similar customers are listed (D-085): same
// name after normalisation, or same mobile. Archived ones are marked (D-104).
import { Alert, Select, Stack, Text, TextInput, Textarea } from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { keepPreviousData } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';

import {
  useMasterCustomersCreate,
  useMasterCustomersDuplicates,
  useMasterCustomersUpdate,
} from '@/api/generated/master/master';
import { CustomerKindEnum, type Customer } from '@/api/generated/model';
import classes from '@/features/admin/admin.module.css';
import { ArchivedBadge, RecordLink } from '@/features/master/Detail';
import { FormDialog } from '@/features/master/FormDialog';
import { RecordPicker, type PickedRecord } from '@/features/master/RecordPicker';
import { bindText, changedValues, recordPath, useRefreshMaster } from '@/features/master/shared';
import { fieldErrors } from '@/i18n/errors';

const FIELDS = [
  'name',
  'kind',
  'id_number',
  'mobile',
  'mobile2',
  'email',
  'usual_office',
  'notes',
] as const;

function initialValues(customer: Customer | undefined) {
  return {
    name: customer?.name ?? '',
    kind: customer?.kind ?? 'individual',
    id_number: '',
    mobile: customer?.mobile ?? '',
    mobile2: customer?.mobile2 ?? '',
    email: customer?.email ?? '',
    notes: customer?.notes ?? '',
  };
}

function Duplicates({ name, mobile, exclude }: { name: string; mobile: string; exclude?: number }) {
  const { t } = useTranslation();
  const [wanted] = useDebouncedValue({ name: name.trim(), mobile: mobile.trim() }, 400);
  const enabled = wanted.name.length >= 3 || wanted.mobile.length >= 6;
  const { data } = useMasterCustomersDuplicates(
    {
      ...(wanted.name && { name: wanted.name }),
      ...(wanted.mobile && { mobile: wanted.mobile }),
      ...(exclude !== undefined && { exclude }),
    },
    { query: { enabled, placeholderData: keepPreviousData } },
  );

  if (!enabled || !data || data.length === 0) return null;

  return (
    <Alert color="sand" variant="light" title={t('master.customers.duplicatesTitle')}>
      <Stack gap={4}>
        <Text size="sm">{t('master.customers.duplicatesText')}</Text>
        <ul className={classes.events}>
          {data.map((match) => (
            <li key={match.id} className={classes.tags}>
              <RecordLink to={recordPath('customers', match.id)}>{match.name}</RecordLink>
              <bdi dir="ltr" className="num">
                {match.code}
              </bdi>
              {match.mobile && (
                <bdi dir="ltr" className="num">
                  {match.mobile}
                </bdi>
              )}
              {match.is_archived && <ArchivedBadge />}
            </li>
          ))}
        </ul>
      </Stack>
    </Alert>
  );
}

interface CustomerFormProps {
  /** Left out to add a new customer. */
  customer?: Customer;
  onClose: () => void;
  onSaved?: () => void;
  /** After adding: given, the caller takes the new record instead of opening its page. */
  onCreated?: (created: Customer) => void;
}

export function CustomerForm({ customer, onClose, onSaved, onCreated }: CustomerFormProps) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const refresh = useRefreshMaster();
  const [initial] = useState(() => initialValues(customer));
  const [values, setValues] = useState(initial);
  const [office, setOffice] = useState<PickedRecord | null>(
    customer?.usual_office
      ? { id: customer.usual_office.id, label: customer.usual_office.name }
      : null,
  );

  const create = useMasterCustomersCreate({
    mutation: {
      onSuccess: async (created) => {
        await refresh();
        onClose();
        if (onCreated) onCreated(created);
        else void navigate(recordPath('customers', created.id));
      },
    },
  });
  const update = useMasterCustomersUpdate({
    mutation: {
      onSuccess: async () => {
        await refresh();
        onSaved?.();
        onClose();
      },
    },
  });
  const mutation = customer ? update : create;
  const errors = fieldErrors(mutation.error);
  const text = bindText(values, setValues, errors);
  const label = (name: string) => t(`master.customers.${name}`);

  const submit = () => {
    const officeId = office?.id ?? null;
    if (customer) {
      const { id_number: idNumber, ...rest } = changedValues(values, initial);
      update.mutate({
        id: customer.id,
        data: {
          ...rest,
          ...(idNumber && { id_number: idNumber.trim() }),
          ...(officeId !== (customer.usual_office?.id ?? null) && { usual_office: officeId }),
        },
      });
    } else {
      create.mutate({ data: { ...values, usual_office: officeId } });
    }
  };

  return (
    <FormDialog
      title={t(customer ? 'master.customers.editTitle' : 'master.customers.add')}
      submitLabel={t(customer ? 'master.save' : 'master.customers.create')}
      pending={mutation.isPending}
      error={mutation.error}
      fields={FIELDS}
      onSubmit={submit}
      onClose={onClose}
    >
      <TextInput {...text('name', label('name'))} aria-required autoComplete="off" />
      <Select
        comboboxProps={{ hideDetached: false }}
        label={label('kind')}
        value={values.kind}
        allowDeselect={false}
        error={errors.kind?.join(' ')}
        data={Object.values(CustomerKindEnum).map((kind) => ({
          value: kind,
          label: t(`master.customers.kinds.${kind}`),
        }))}
        onChange={(kind) => {
          if (kind) setValues((old) => ({ ...old, kind: kind }));
        }}
      />
      <TextInput
        {...text('id_number', label(customer ? 'newIdNumber' : 'idNumber'))}
        description={customer?.id_masked ? t('master.customers.keepIdHint') : undefined}
        dir="ltr"
        inputMode="numeric"
        autoComplete="off"
      />
      <TextInput
        {...text('mobile', label('mobile'))}
        dir="ltr"
        inputMode="tel"
        autoComplete="off"
      />
      <TextInput
        {...text('mobile2', label('mobile2'))}
        dir="ltr"
        inputMode="tel"
        autoComplete="off"
      />
      <Duplicates
        name={values.name}
        mobile={values.mobile}
        {...(customer && { exclude: customer.id })}
      />
      <TextInput {...text('email', label('email'))} dir="ltr" type="email" autoComplete="off" />
      <RecordPicker
        kind="offices"
        label={label('usualOffice')}
        value={office}
        onChange={setOffice}
        error={errors.usual_office?.join(' ')}
      />
      <Textarea {...text('notes', label('notes'))} autosize minRows={2} />
    </FormDialog>
  );
}
