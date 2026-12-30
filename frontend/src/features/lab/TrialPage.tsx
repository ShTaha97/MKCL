// Trial records (D-126): how many there are, and «حذف التجريبي» (type the word حذف).
// There is no reset-all: database backups cover that need.
import { Alert, Button, Group, Table, Text, TextInput } from '@mantine/core';
import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { useTrialCounts, useTrialDelete } from '@/api/generated/lab/lab';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { errorMessage, fieldErrors } from '@/i18n/errors';
import { formatNumber } from '@/i18n/format';

const CONFIRM_WORD = 'حذف';

export function TrialPage() {
  const { t } = useTranslation();
  const client = useQueryClient();
  const { data, error } = useTrialCounts({ query: { staleTime: 0 } });
  const [confirm, setConfirm] = useState('');
  const [message, setMessage] = useState('');
  const remove = useTrialDelete({
    mutation: {
      onSuccess: async (body) => {
        setConfirm('');
        await client.invalidateQueries();
        const total = Object.values(body.deleted).reduce((sum, count) => sum + count, 0);
        setMessage(t('trial.deleted', { count: total }));
      },
    },
  });
  const errors = fieldErrors(remove.error);
  const counts = Object.entries(data?.counts ?? {});
  const total = counts.reduce((sum, [, count]) => sum + count, 0);
  const label = (key: string) => t(`trial.${key}`);

  return (
    <div className={adminClasses.page}>
      <Text c="dimmed">{label('intro')}</Text>
      {!data ? (
        <QueryPending error={error} />
      ) : (
        <div className={adminClasses.sheet}>
          <Table className={adminClasses.table}>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{label('kind')}</Table.Th>
                <Table.Th>{label('count')}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {counts.map(([name, count]) => (
                <Table.Tr key={name}>
                  <Table.Td>{t(`trial.models.${name}`, { defaultValue: name })}</Table.Td>
                  <Table.Td className="num">{formatNumber(count)}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
          <form
            className={adminClasses.section}
            onSubmit={(event) => {
              event.preventDefault();
              setMessage('');
              remove.mutate({ data: { confirm } });
            }}
          >
            {remove.error && Object.keys(errors).length === 0 ? (
              <Alert color="clay" variant="light" mb="sm">
                {errorMessage(remove.error)}
              </Alert>
            ) : null}
            <Group align="flex-end">
              <TextInput
                label={t('trial.confirmLabel', { word: CONFIRM_WORD })}
                autoComplete="off"
                value={confirm}
                error={errors.confirm?.join(' ')}
                onChange={(event) => setConfirm(event.currentTarget.value)}
              />
              <Button
                type="submit"
                color="clay"
                mih={44}
                loading={remove.isPending}
                disabled={total === 0 || confirm.trim() !== CONFIRM_WORD}
              >
                {label('delete')}
              </Button>
            </Group>
            <Text role="status" size="sm" c="green" mt="xs">
              {message}
            </Text>
          </form>
        </div>
      )}
    </div>
  );
}
