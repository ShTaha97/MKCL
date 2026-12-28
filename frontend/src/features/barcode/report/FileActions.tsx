// The workflow actions on a report's file (spec §4.2). Each shows only when the server's
// flag allows it; every action answers with the report, which replaces the one shown.
import { Alert, Button, FileButton, Group, Stack, Text, Textarea } from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  barcodeReportsDestroy,
  barcodeReportsFinalApprove,
  barcodeReportsReject,
  barcodeReportsRestamp,
  barcodeReportsReupload,
  barcodeReportsSend,
  barcodeReportsUpload,
} from '@/api/generated/barcode/barcode';
import type { Report } from '@/api/generated/model';
import { AdminDialog } from '@/features/admin/AdminDialog';
import { useRefreshBarcode } from '@/features/barcode/shared';
import { errorMessage, fieldErrors } from '@/i18n/errors';
import { uploadFile } from '@/lib/upload';

type Confirmed = 'send' | 'reject' | 'final' | 'restamp' | 'delete';

const RUN: Record<Exclude<Confirmed, 'delete'>, (id: number, reason: string) => Promise<Report>> = {
  send: (id) => barcodeReportsSend(id),
  reject: (id, reason) => barcodeReportsReject(id, { reason }),
  final: (id) => barcodeReportsFinalApprove(id),
  restamp: (id) => barcodeReportsRestamp(id),
};

interface FileActionsProps {
  report: Report;
  onDone: (message: string) => void;
  onDeleted: () => void;
}

function UploadButton({
  report,
  replace,
  onDone,
}: {
  report: Report;
  replace: boolean;
  onDone: (message: string) => void;
}) {
  const { t } = useTranslation();
  const refresh = useRefreshBarcode();
  const [progress, setProgress] = useState<[number, number] | null>(null);
  const upload = useMutation({
    mutationFn: async (file: File) => {
      const id = await uploadFile(file, {
        kind: 'pdf',
        onProgress: (sent, total) => setProgress([sent, total]),
      });
      const send = replace ? barcodeReportsReupload : barcodeReportsUpload;
      return send(report.id, { file: id });
    },
    onSettled: () => setProgress(null),
    onSuccess: async (updated) => {
      await refresh(updated);
      onDone(t('barcode.actions.uploaded'));
    },
  });
  const action = replace ? 'reup' : report.has_file ? 'replace' : 'upload';

  return (
    <>
      <FileButton
        accept="application/pdf,.pdf"
        onChange={(file) => {
          if (file) {
            onDone('');
            upload.mutate(file);
          }
        }}
      >
        {(props) => (
          <Button {...props} mih={44} loading={upload.isPending}>
            {t(`barcode.actions.${action}`)}
          </Button>
        )}
      </FileButton>
      {progress && (
        <Text size="sm" c="dimmed" className="num">
          {t('barcode.actions.progress', { sent: progress[0], total: progress[1] })}
        </Text>
      )}
      {Boolean(upload.error) && (
        <Alert color="clay" variant="light" w="100%">
          {fieldErrors(upload.error).file?.join(' ') ?? errorMessage(upload.error)}
        </Alert>
      )}
    </>
  );
}

export function FileActions({ report, onDone, onDeleted }: FileActionsProps) {
  const { t } = useTranslation();
  const refresh = useRefreshBarcode();
  const { flags } = report;
  const [open, setOpen] = useState<Confirmed | null>(null);
  const [reason, setReason] = useState('');
  const [missing, setMissing] = useState(false);

  const action = useMutation({
    mutationFn: async (which: Confirmed): Promise<Report | null> => {
      if (which === 'delete') {
        await barcodeReportsDestroy(report.id);
        return null;
      }
      return RUN[which](report.id, reason.trim());
    },
    onSuccess: async (updated, which) => {
      setOpen(null);
      if (updated === null) {
        await refresh();
        onDeleted();
        return;
      }
      await refresh(updated);
      onDone(t(`barcode.actions.done.${which}`));
    },
  });

  const start = (which: Confirmed) => {
    onDone('');
    action.reset();
    setReason('');
    setMissing(false);
    setOpen(which);
  };
  const close = () => {
    setOpen(null);
    action.reset();
  };
  const confirm = () => {
    if (open === 'reject' && reason.trim() === '') {
      setMissing(true);
      return;
    }
    if (open) action.mutate(open);
  };

  const buttons: [Confirmed, boolean][] = [
    ['send', flags.send],
    ['final', flags.final],
    ['reject', flags.reject],
    ['restamp', flags.restamp],
    ['delete', flags.delete],
  ];
  const reasonError = missing
    ? t('errors.reason_required')
    : fieldErrors(action.error).reason?.join(' ');

  return (
    <>
      {flags.upload && <UploadButton report={report} replace={false} onDone={onDone} />}
      {flags.reup && <UploadButton report={report} replace onDone={onDone} />}
      {buttons
        .filter(([, allowed]) => allowed)
        .map(([which]) => (
          <Button
            key={which}
            mih={44}
            variant={which === 'final' || which === 'send' ? 'filled' : 'default'}
            color={which === 'reject' || which === 'delete' ? 'clay' : undefined}
            onClick={() => start(which)}
          >
            {t(`barcode.actions.${which}`)}
          </Button>
        ))}

      {open && (
        <AdminDialog title={t(`barcode.actions.${open}`)} locked={action.isPending} onClose={close}>
          <Stack gap="md">
            {Boolean(action.error) && !fieldErrors(action.error).reason && (
              <Alert color="clay" variant="light">
                {errorMessage(action.error)}
              </Alert>
            )}
            <Text>{t(`barcode.actions.confirm.${open}`, { number: report.number })}</Text>
            {open === 'reject' && (
              <Textarea
                label={t('barcode.actions.reason')}
                aria-required
                autosize
                minRows={3}
                maxLength={2000}
                value={reason}
                error={reasonError}
                onChange={(event) => {
                  setReason(event.currentTarget.value);
                  setMissing(false);
                }}
              />
            )}
            <Group justify="flex-end">
              <Button variant="default" mih={44} disabled={action.isPending} onClick={close}>
                {t('common.cancel')}
              </Button>
              <Button
                mih={44}
                color={open === 'reject' || open === 'delete' ? 'clay' : undefined}
                loading={action.isPending}
                onClick={confirm}
              >
                {t(`barcode.actions.${open}`)}
              </Button>
            </Group>
          </Stack>
        </AdminDialog>
      )}
    </>
  );
}
