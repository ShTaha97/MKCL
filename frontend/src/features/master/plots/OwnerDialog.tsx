// Record a plot's new current owner (D-087): a name as on the deed, an optional
// customer link and a "since" date. Earlier owners stay as previous.
import { Text, TextInput } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { useMasterPlotsOwnersCreate } from '@/api/generated/master/master';
import type { Plot } from '@/api/generated/model';
import { FormDialog } from '@/features/master/FormDialog';
import { RecordPicker, type PickedRecord } from '@/features/master/RecordPicker';
import { orNull, useRefreshMaster } from '@/features/master/shared';
import { fieldErrors } from '@/i18n/errors';

interface OwnerDialogProps {
  plot: Plot;
  onClose: () => void;
  onSaved: () => void;
}

export function OwnerDialog({ plot, onClose, onSaved }: OwnerDialogProps) {
  const { t } = useTranslation();
  const refresh = useRefreshMaster();
  const [name, setName] = useState('');
  const [since, setSince] = useState('');
  const [customer, setCustomer] = useState<PickedRecord | null>(null);
  const save = useMasterPlotsOwnersCreate({
    mutation: {
      onSuccess: async () => {
        await refresh();
        onSaved();
        onClose();
      },
    },
  });
  const errors = fieldErrors(save.error);

  return (
    <FormDialog
      title={t('master.plots.setOwner')}
      submitLabel={t('master.plots.setOwner')}
      pending={save.isPending}
      error={save.error}
      fields={['name', 'customer', 'since']}
      onSubmit={() =>
        save.mutate({
          id: plot.id,
          data: { name: name.trim(), customer: customer?.id ?? null, since: orNull(since) },
        })
      }
      onClose={onClose}
    >
      <Text size="sm">{t('master.plots.ownerNote')}</Text>
      <TextInput
        label={t('master.plots.ownerName')}
        value={name}
        error={errors.name?.join(' ')}
        aria-required
        autoComplete="off"
        onChange={(event) => setName(event.currentTarget.value)}
      />
      <RecordPicker
        kind="customers"
        label={t('master.plots.ownerCustomer')}
        value={customer}
        onChange={(picked) => {
          setCustomer(picked);
          // The customer's name is usually the deed's name.
          if (picked && name.trim() === '') setName(picked.label.replace(/ \([^)]*\)$/, ''));
        }}
        error={errors.customer?.join(' ')}
      />
      <TextInput
        label={t('master.plots.since')}
        type="date"
        dir="ltr"
        value={since}
        error={errors.since?.join(' ')}
        onChange={(event) => setSince(event.currentTarget.value)}
      />
    </FormDialog>
  );
}
