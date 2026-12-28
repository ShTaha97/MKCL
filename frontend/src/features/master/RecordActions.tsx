// Archive, restore and delete, each behind a confirmation (D-089). A record something
// points to cannot be deleted (409 `in_use`): the dialog then offers to archive it.
import { Alert, Button, Group, Stack, Text } from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { AdminDialog } from '@/features/admin/AdminDialog';
import { useRefreshMaster } from '@/features/master/shared';
import { errorCode, errorMessage } from '@/i18n/errors';

type Action = 'archive' | 'restore' | 'delete';

interface RecordActionsProps {
  archived: boolean;
  run: Record<Action, () => Promise<unknown>>;
  /** After a delete: leave the record's page. */
  onDeleted: () => void;
  onDone: (message: string) => void;
  /** What to mark out of date afterwards; master data by default. */
  refresh?: (options?: { active?: boolean }) => Promise<void>;
}

const TITLES: Record<Action, string> = {
  archive: 'master.archive',
  restore: 'master.restore',
  delete: 'master.delete',
};

const TEXTS: Record<Action, string> = {
  archive: 'master.archiveText',
  restore: 'master.restoreText',
  delete: 'master.deleteText',
};

export function RecordActions({
  archived,
  run,
  onDeleted,
  onDone,
  refresh: givenRefresh,
}: RecordActionsProps) {
  const { t } = useTranslation();
  const refreshMaster = useRefreshMaster();
  const refresh = givenRefresh ?? refreshMaster;
  const [open, setOpen] = useState<Action | null>(null);

  const action = useMutation({
    mutationFn: (which: Action) => run[which](),
    onSuccess: async (_, which) => {
      setOpen(null);
      if (which === 'delete') {
        onDeleted();
        await refresh({ active: false });
        return;
      }
      await refresh();
      onDone(t(which === 'archive' ? 'master.archivedDone' : 'master.restoredDone'));
    },
  });

  const inUse = action.variables === 'delete' && errorCode(action.error) === 'in_use';
  const close = () => {
    setOpen(null);
    action.reset();
  };
  const start = (which: Action) => {
    onDone('');
    action.reset();
    setOpen(which);
  };

  return (
    <>
      {archived ? (
        <Button variant="default" mih={44} onClick={() => start('restore')}>
          {t('master.restore')}
        </Button>
      ) : (
        <Button variant="default" mih={44} onClick={() => start('archive')}>
          {t('master.archive')}
        </Button>
      )}
      <Button variant="default" color="clay" mih={44} onClick={() => start('delete')}>
        {t('master.delete')}
      </Button>

      {open && (
        <AdminDialog title={t(TITLES[open])} locked={action.isPending} onClose={close}>
          <Stack gap="md">
            {Boolean(action.error) && (
              <Alert color="clay" variant="light">
                {errorMessage(action.error)}
              </Alert>
            )}
            {!inUse && <Text>{t(TEXTS[open])}</Text>}
            <Group justify="flex-end">
              <Button variant="default" mih={44} disabled={action.isPending} onClick={close}>
                {t('common.cancel')}
              </Button>
              {inUse ? (
                !archived && (
                  <Button
                    mih={44}
                    loading={action.isPending}
                    onClick={() => action.mutate('archive')}
                  >
                    {t('master.archiveInstead')}
                  </Button>
                )
              ) : (
                <Button
                  mih={44}
                  color={open === 'delete' ? 'clay' : undefined}
                  loading={action.isPending}
                  onClick={() => action.mutate(open)}
                >
                  {t(open === 'delete' ? 'master.delete' : 'common.confirm')}
                </Button>
              )}
            </Group>
          </Stack>
        </AdminDialog>
      )}
    </>
  );
}
