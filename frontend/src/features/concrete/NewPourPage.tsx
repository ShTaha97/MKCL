// «طلب صبّة جديد» (old pour request form, doc90:110-138): the client is required; the rest
// is free text as in the old form. The pour number P-YYYY-NNNN is given on saving.
import { Button, Checkbox, Fieldset, Select, Text, TextInput } from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';

import type { PourShapeEnum } from '@/api/generated/model';
import { concretePoursCreate } from '@/api/generated/concrete/concrete';
import adminClasses from '@/features/admin/admin.module.css';
import { RecordPicker, type PickedRecord } from '@/features/master/RecordPicker';
import { IDEMPOTENCY_HEADER } from '@/features/offline/resendQueue';
import { errorMessage, fieldErrors } from '@/i18n/errors';

import classes from './concrete.module.css';
import { pourPath, useRefreshConcrete } from './shared';

const TEXTS = [
  'project_text',
  'pour_location',
  'consultant',
  'address',
  'sta',
  'strength',
  'cement_content',
  'batching_plant',
] as const;
type TextField = (typeof TEXTS)[number];

export function NewPourPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const refresh = useRefreshConcrete();
  const key = useRef(crypto.randomUUID());
  const [customer, setCustomer] = useState<PickedRecord | null>(null);
  const [texts, setTexts] = useState<Record<TextField, string>>(
    () => Object.fromEntries(TEXTS.map((name) => [name, ''])) as Record<TextField, string>,
  );
  const [cement, setCement] = useState<string | null>('OPC');
  const [shape, setShape] = useState<PourShapeEnum>('cylinder');
  const [appointment, setAppointment] = useState('');
  const [trial, setTrial] = useState(false);
  const create = useMutation({
    mutationFn: () =>
      concretePoursCreate(
        {
          customer: customer?.id ?? 0,
          ...texts,
          cement_type: cement ?? '',
          shape,
          appointment: appointment ? new Date(appointment).toISOString() : null,
          is_trial: trial,
        },
        { headers: { [IDEMPOTENCY_HEADER]: key.current } },
      ),
    onSuccess: async (pour) => {
      await refresh();
      await navigate(pourPath(pour.id));
    },
  });
  const errors = fieldErrors(create.error);

  return (
    <form
      className={classes.page}
      onSubmit={(event) => {
        event.preventDefault();
        create.mutate();
      }}
    >
      <h2 className={classes.title}>{t('concrete.new.title')}</h2>
      <Fieldset legend={t('concrete.new.request')} className={adminClasses.fieldset}>
        <RecordPicker
          kind="customers"
          label={t('concrete.fields.customer')}
          value={customer}
          onChange={setCustomer}
          error={errors.customer?.[0]}
          required
        />
        <div className={classes.grid}>
          {TEXTS.map((name) => (
            <TextInput
              key={name}
              label={t(`concrete.fields.${name}`)}
              value={texts[name]}
              error={errors[name]?.[0]}
              onChange={(event) => {
                const value = event.currentTarget.value;
                setTexts((prev) => ({ ...prev, [name]: value }));
              }}
            />
          ))}
          <Select
            label={t('concrete.fields.cement_type')}
            value={cement}
            onChange={setCement}
            data={['OPC', 'SRC']}
            comboboxProps={{ hideDetached: false }}
          />
          <Select
            label={t('concrete.fields.shape')}
            value={shape}
            onChange={(value) => setShape(value ?? 'cylinder')}
            data={(['cylinder', 'cube'] as const).map((value) => ({
              value,
              label: t(`concrete.shapes.${value}`),
            }))}
            comboboxProps={{ hideDetached: false }}
          />
          <TextInput
            type="datetime-local"
            dir="ltr"
            label={t('concrete.fields.appointment')}
            value={appointment}
            onChange={(event) => setAppointment(event.currentTarget.value)}
          />
        </div>
        <Checkbox
          mt="sm"
          label={t('concrete.new.trial')}
          checked={trial}
          onChange={(event) => setTrial(event.currentTarget.checked)}
        />
      </Fieldset>
      {create.error && !Object.keys(errors).length ? (
        <Text c="clay" role="alert">
          {errorMessage(create.error)}
        </Text>
      ) : null}
      <div>
        <Button type="submit" mih={44} loading={create.isPending} disabled={!customer}>
          {t('concrete.new.save')}
        </Button>
      </div>
    </form>
  );
}
