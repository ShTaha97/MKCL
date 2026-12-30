// Bulk final approval (D-116, D-118 §9): one job on the server, and a status line here:
// running, or done with n failed. The job is read again on demand, and polled every 3 s
// only while a job this person started is running (the one exception to D-070).
import { Alert, Button, Group, Stack, Text } from '@mantine/core';
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { useBarcodeJobsCreate, useBarcodeJobsRetrieve } from '@/api/generated/barcode/barcode';
import { AdminDialog } from '@/features/admin/AdminDialog';
import classes from '@/features/barcode/barcode.module.css';
import { JOB_POLL_MS, useRefreshBarcode } from '@/features/barcode/shared';
import { codeMessage, errorMessage } from '@/i18n/errors';

export function BulkStatus({ id, onClose }: { id: number; onClose: () => void }) {
  const { t } = useTranslation();
  const refresh = useRefreshBarcode();
  const { data, error, refetch, isFetching } = useBarcodeJobsRetrieve(id, {
    query: {
      staleTime: 0,
      refetchInterval: (query) => (query.state.data?.state === 'done' ? false : JOB_POLL_MS),
    },
  });
  const finished = data?.state === 'done';
  const seenRunning = useRef(false);

  // When a job seen running ends, the list and the counts change.
  useEffect(() => {
    if (!data) return;
    if (!finished) seenRunning.current = true;
    else if (seenRunning.current) {
      seenRunning.current = false;
      void refresh();
    }
  }, [data, finished, refresh]);

  if (!data) {
    return error ? (
      <Alert color="clay" variant="light" withCloseButton onClose={onClose}>
        {errorMessage(error)}
      </Alert>
    ) : null;
  }

  return (
    <div className={classes.status} role="status">
      <Stack gap={2} style={{ flex: '1 1 260px' }}>
        <Text fw={600}>
          {finished
            ? t('barcode.bulk.done', { done: data.done, failed: data.failed })
            : t('barcode.bulk.running', { done: data.done + data.failed, total: data.total })}
        </Text>
        {data.failures.map((failure) => (
          <Text key={failure.report} size="sm" className="num">
            {t('barcode.bulk.failure', { report: failure.report, text: codeMessage(failure.code) })}
          </Text>
        ))}
      </Stack>
      <Group gap="xs">
        {!finished && (
          <Button variant="default" mih={44} loading={isFetching} onClick={() => void refetch()}>
            {t('barcode.bulk.refresh')}
          </Button>
        )}
        {finished && (
          <Button variant="default" mih={44} onClick={onClose}>
            {t('common.close')}
          </Button>
        )}
      </Group>
    </div>
  );
}

interface BulkApproveProps {
  selected: number[];
  onStarted: (jobId: number) => void;
}

export function BulkApproveButton({ selected, onStarted }: BulkApproveProps) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const start = useBarcodeJobsCreate({
    mutation: {
      onSuccess: (job) => {
        setOpen(false);
        onStarted(job.id);
      },
    },
  });

  return (
    <>
      <Button
        mih={44}
        disabled={selected.length === 0}
        onClick={() => {
          start.reset();
          setOpen(true);
        }}
      >
        {t('barcode.bulk.approve', { count: selected.length })}
      </Button>
      {open && (
        <AdminDialog
          title={t('barcode.bulk.title')}
          locked={start.isPending}
          onClose={() => setOpen(false)}
        >
          <Stack gap="md">
            {Boolean(start.error) && (
              <Alert color="clay" variant="light">
                {errorMessage(start.error)}
              </Alert>
            )}
            <Text>{t('barcode.bulk.confirm', { count: selected.length })}</Text>
            <Group justify="flex-end">
              <Button
                variant="default"
                mih={44}
                disabled={start.isPending}
                onClick={() => setOpen(false)}
              >
                {t('common.cancel')}
              </Button>
              <Button
                mih={44}
                loading={start.isPending}
                onClick={() => start.mutate({ data: { action: 'approve', reports: selected } })}
              >
                {t('barcode.actions.final')}
              </Button>
            </Group>
          </Stack>
        </AdminDialog>
      )}
    </>
  );
}
