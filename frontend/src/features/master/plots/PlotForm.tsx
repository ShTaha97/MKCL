// Register or edit a plot (D-086, D-092, D-105). Any saved change cancels its approval.
import { Alert, Select, TextInput } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';

import { useMasterPlotsCreate, useMasterPlotsUpdate } from '@/api/generated/master/master';
import { IdTypeEnum, type Plot, type PlotWriteRequest } from '@/api/generated/model';
import classes from '@/features/admin/admin.module.css';
import { FormDialog } from '@/features/master/FormDialog';
import {
  bindText,
  changedValues,
  orNull,
  recordPath,
  useRefreshMaster,
} from '@/features/master/shared';
import { fieldErrors } from '@/i18n/errors';

const FIELDS = [
  'city',
  'plan',
  'plot_number',
  'district',
  'id_type',
  'deed_number',
  'deed_date',
  'area_m2',
  'lat',
  'lng',
] as const;

const NULLABLE = ['deed_date', 'area_m2', 'lat', 'lng'] as const;

function initialValues(plot: Plot | undefined) {
  return {
    city: plot?.city ?? 'المدينة المنورة',
    plan: plot?.plan ?? '',
    plot_number: plot?.plot_number ?? '',
    district: plot?.district ?? '',
    id_type: plot?.id_type ?? '',
    deed_number: plot?.deed_number ?? '',
    deed_date: plot?.deed_date ?? '',
    area_m2: plot?.area_m2 ?? '',
    lat: plot?.lat ?? '',
    lng: plot?.lng ?? '',
  };
}

type Values = ReturnType<typeof initialValues>;

/** Empty optional dates and numbers go as null. */
function toRequest(values: Partial<Values>): Partial<PlotWriteRequest> {
  const data: Record<string, string | null> = { ...values };
  for (const name of NULLABLE) {
    const value = values[name];
    if (value !== undefined) data[name] = orNull(value);
  }
  return data;
}

interface PlotFormProps {
  plot?: Plot;
  onClose: () => void;
  onSaved?: () => void;
}

export function PlotForm({ plot, onClose, onSaved }: PlotFormProps) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const refresh = useRefreshMaster();
  const [initial] = useState(() => initialValues(plot));
  const [values, setValues] = useState<Values>(initial);

  const create = useMasterPlotsCreate({
    mutation: {
      onSuccess: async (created) => {
        await refresh();
        onClose();
        void navigate(recordPath('plots', created.id));
      },
    },
  });
  const update = useMasterPlotsUpdate({
    mutation: {
      onSuccess: async () => {
        await refresh();
        onSaved?.();
        onClose();
      },
    },
  });
  const mutation = plot ? update : create;
  const errors = fieldErrors(mutation.error);
  const text = bindText(values, setValues, errors);
  const label = (name: string) => t(`master.plots.${name}`);
  const number = { dir: 'ltr', inputMode: 'decimal', autoComplete: 'off' } as const;

  return (
    <FormDialog
      title={t(plot ? 'master.plots.editTitle' : 'master.plots.add')}
      submitLabel={t(plot ? 'master.save' : 'master.plots.create')}
      pending={mutation.isPending}
      error={mutation.error}
      fields={FIELDS}
      onSubmit={() => {
        if (plot) update.mutate({ id: plot.id, data: toRequest(changedValues(values, initial)) });
        else create.mutate({ data: toRequest(values) as PlotWriteRequest });
      }}
      onClose={onClose}
    >
      {plot?.approved_at && (
        <Alert color="sand" variant="light">
          {label('editCancels')}
        </Alert>
      )}
      <div className={classes.grid}>
        <TextInput {...text('city', label('city'))} autoComplete="off" />
        <TextInput {...text('district', label('district'))} autoComplete="off" />
        <TextInput {...text('plan', label('plan'))} aria-required autoComplete="off" />
        <TextInput {...text('plot_number', label('plotNumber'))} aria-required autoComplete="off" />
        <Select
          comboboxProps={{ hideDetached: false }}
          label={label('idType')}
          value={values.id_type || null}
          clearable
          error={errors.id_type?.join(' ')}
          data={Object.values(IdTypeEnum).map((value) => ({
            value,
            label: t(`master.plots.idTypes.${value}`),
          }))}
          onChange={(value) => setValues((old) => ({ ...old, id_type: value ?? '' }))}
        />
        <TextInput {...text('deed_number', label('deedNumber'))} {...number} />
        <TextInput {...text('deed_date', label('deedDate'))} type="date" dir="ltr" />
        <TextInput {...text('area_m2', label('area'))} {...number} />
        <TextInput {...text('lat', label('lat'))} {...number} />
        <TextInput {...text('lng', label('lng'))} {...number} />
      </div>
    </FormDialog>
  );
}
