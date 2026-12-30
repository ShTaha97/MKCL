// Bulk final approval (D-116, D-118 §9, D-153): one job on the server, and its progress
// here: waiting, then the old system's line with a bar, then done with n failed. The first
// failed reports are listed with links. The job is read again on demand, and polled every
// 3 s only while a job this person started is running (the one exception to D-070).
import { Alert, Button, Group, List, Progress, Stack, Text } from '@mantine/core';
import type { TFunction } from 'i18next';
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { useBarcodeJobsCreate, useBarcodeJobsRetrieve } from '@/api/generated/barcode/barcode';
import type { BulkJob } from '@/api/generated/model';
import adminClasses from '@/features/admin/admin.module.css';
import { AdminDialog } from '@/features/admin/AdminDialog';
import classes from '@/features/barcode/barcode.module.css';
import { JOB_POLL_MS, reportPath, useRefreshBarcode } from '@/features/barcode/shared';
import { codeMessage, errorMessage } from '@/i18n/errors';

/**
 * The old system's line: «تم n من N — تعذر m — المتبقي تقريبًا k دقيقة».
 * `now` is when the job was read; the time left assumes the pace so far holds.
 */
function progressLine(t: TFunction, job: BulkJob, now: number): string {
  if (job.state === 'pending') return t('barcode.bulk.waiting');
  const handled = job.done + job.failed;
  const parts = [t('barcode.bulk.progress', { done: handled, total: job.total })];
  if (job.failed > 0) parts.push(t('barcode.bulk.progressFailed', { failed: job.failed }));
  if (handled > 0 && job.started_at !== null) {
    const elapsed = Math.max(0, now - Date.parse(job.started_at));
    const minutes = Math.round((elapsed / 60_000 / handled) * (job.total - handled));
    parts.push(
      minutes > 0 ? t('barcode.bulk.remaining', { minutes }) : t('barcode.bulk.remainingSoon'),
    );
  }
  return parts.join(' — ');
}

function BulkFailures({ job }: { job: BulkJob }) {
  const { t } = useTranslation();
  const more = job.failed - job.failures.length;
  if (job.failures.length === 0) return null;

  return (
    <>
      <List size="sm" listStyleType="none" aria-label={t('barcode.bulk.failures')}>
        {job.failures.map((failure) => (
          <List.Item key={failure.report}>
            {failure.number ? (
              <Link to={reportPath(failure.report)} className={adminClasses.link}>
                <bdi dir="ltr" className="num">
                  {failure.number}
                </bdi>
              </Link>
            ) : (
              // The report no longer exists: there is nothing to link to.
              <bdi dir="ltr" className="num">
                #{failure.report}
              </bdi>
            )}
            {`: ${codeMessage(failure.code)}`}
          </List.Item>
        ))}
      </List>
      {more > 0 && (
        <Text size="sm" className="num">
          {t('barcode.bulk.more', { count: more })}
        </Text>
      )}
    </>
  );
}

export function BulkStatus({ id, onClose }: { id: number; onClose: () => void }) {
  const { t } = useTranslation();
  const refresh = useRefreshBarcode();
  const { data, dataUpdatedAt, error, refetch, isFetching } = useBarcodeJobsRetrieve(id, {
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

  const percent = data.total > 0 ? Math.round(((data.done + data.failed) / data.total) * 100) : 0;

  return (
    <div className={classes.status} role="status">
      <Stack gap={2} style={{ flex: '1 1 260px' }}>
        <Text fw={600}>
          {finished
            ? t('barcode.bulk.done', { done: data.done, failed: data.failed })
            : progressLine(t, data, dataUpdatedAt)}
        </Text>
        {!finished && (
          <Progress.Root>
            <Progress.Section value={percent} aria-label={t('barcode.bulk.progressLabel')} />
          </Progress.Root>
        )}
        <BulkFailures job={data} />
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
