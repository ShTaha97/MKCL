// Find a customer by the whole ID/CR number (D-103): a POST, so the number never
// lands in an address or a log. Each search is audited by the server.
import { Stack, Text, TextInput } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { useMasterCustomersFindById } from '@/api/generated/master/master';
import classes from '@/features/admin/admin.module.css';
import { ArchivedBadge, RecordLink } from '@/features/master/Detail';
import { FormDialog } from '@/features/master/FormDialog';
import { recordPath } from '@/features/master/shared';
import { fieldErrors } from '@/i18n/errors';

export function FindByIdDialog({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation();
  const [number, setNumber] = useState('');
  // gcTime 0: the number must not stay in the cache.
  const find = useMasterCustomersFindById({ mutation: { gcTime: 0 } });
  const errors = fieldErrors(find.error);

  return (
    <FormDialog
      title={t('master.customers.findById')}
      submitLabel={t('master.customers.findSubmit')}
      pending={find.isPending}
      error={find.error}
      fields={['id_number']}
      onSubmit={() => find.mutate({ data: { id_number: number.trim() } })}
      onClose={onClose}
    >
      <TextInput
        label={t('master.customers.idNumber')}
        description={t('master.customers.findNote')}
        value={number}
        error={errors.id_number?.join(' ')}
        dir="ltr"
        inputMode="numeric"
        autoComplete="off"
        aria-required
        data-autofocus
        onChange={(event) => setNumber(event.currentTarget.value)}
      />
      {find.data && (
        <Stack gap={0} role="status">
          {find.data.length === 0 ? (
            <Text c="dimmed">{t('master.customers.findNone')}</Text>
          ) : (
            find.data.map((customer) => (
              <div key={customer.id} className={classes.tags}>
                <RecordLink to={recordPath('customers', customer.id)}>{customer.name}</RecordLink>
                <bdi dir="ltr" className="num">
                  {customer.code}
                </bdi>
                {customer.is_archived && <ArchivedBadge />}
              </div>
            ))
          )}
        </Stack>
      )}
    </FormDialog>
  );
}
