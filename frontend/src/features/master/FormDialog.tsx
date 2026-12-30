// A create/edit form in a dialog. Errors for the form's own fields show under them;
// anything else (another field, or no field) goes in the alert at the top.
import { Alert, Button, Group, Stack } from '@mantine/core';
import type { ReactNode, SyntheticEvent } from 'react';
import { useTranslation } from 'react-i18next';

import { AdminDialog } from '@/features/admin/AdminDialog';
import { errorMessage, fieldErrors } from '@/i18n/errors';

interface FormDialogProps {
  title: string;
  submitLabel: string;
  pending: boolean;
  error: unknown;
  /** The fields that show their own errors. */
  fields: readonly string[];
  onSubmit: () => void;
  onClose: () => void;
  children: ReactNode;
}

export function FormDialog({
  title,
  submitLabel,
  pending,
  error,
  fields,
  onSubmit,
  onClose,
  children,
}: FormDialogProps) {
  const { t } = useTranslation();
  const errors = fieldErrors(error);
  const elsewhere = Object.entries(errors)
    .filter(([name]) => !fields.includes(name))
    .flatMap(([, messages]) => messages);
  const shownBelow = Object.keys(errors).length > elsewhere.length;

  const submit = (event: SyntheticEvent) => {
    event.preventDefault();
    if (!pending) onSubmit();
  };

  return (
    <AdminDialog title={title} locked={pending} onClose={onClose}>
      <form onSubmit={submit} noValidate>
        <Stack gap="sm">
          {Boolean(error) && (elsewhere.length > 0 || !shownBelow) && (
            <Alert color="clay" variant="light">
              {elsewhere.length > 0 ? elsewhere.join(' ') : errorMessage(error)}
            </Alert>
          )}
          {children}
          <Group justify="flex-end">
            <Button variant="default" mih={44} disabled={pending} onClick={onClose}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" mih={44} loading={pending}>
              {submitLabel}
            </Button>
          </Group>
        </Stack>
      </form>
    </AdminDialog>
  );
}
