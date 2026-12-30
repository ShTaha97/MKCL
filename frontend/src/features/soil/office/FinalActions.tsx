// The final approver's actions (D-139 #5, #7, D-141): approve and issue (a written reason
// when unpaid), send back to the reviewer with a reason, and after issue a corrected copy
// under the same QR. Used on the final-approval cards and on the project page.
import { Alert, Button, FileInput, Text, Textarea } from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { soilFinalApprove, soilFinalCorrect, soilFinalReject } from '@/api/generated/soil/soil';
import { FormDialog } from '@/features/master/FormDialog';
import { fieldErrors } from '@/i18n/errors';
import { uploadFile } from '@/lib/upload';

type Which = 'approve' | 'reject' | 'correct';

export interface FinalTarget {
  id: number;
  mg: string;
  /** True paid, false unpaid, null when this person may not see payments. */
  paid: boolean | null;
}

function FinalDialog({
  which,
  target,
  onDone,
  onClose,
}: {
  which: Which;
  target: FinalTarget;
  onDone: (message: string) => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const label = (name: string, options: Record<string, unknown> = {}) =>
    t(`soil.final.${name}`, options);
  const [reason, setReason] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [missing, setMissing] = useState(false);
  const action = useMutation({
    mutationFn: async () => {
      if (which === 'approve') {
        return soilFinalApprove(target.id, { reason: reason.trim(), expected: 9 });
      }
      if (which === 'reject') {
        return soilFinalReject(target.id, { reason: reason.trim(), expected: 9 });
      }
      const id = await uploadFile(file as File, { kind: 'pdf' });
      return soilFinalCorrect(target.id, { file: id, reason: reason.trim() });
    },
    onSuccess: () => {
      onDone(label(`done.${which}`, { mg: target.mg }));
      onClose();
    },
  });
  const errors = fieldErrors(action.error);
  const needsReason = which !== 'approve' || target.paid === false;
  const showReason = which !== 'approve' || target.paid !== true;

  const submit = () => {
    if ((needsReason && reason.trim() === '') || (which === 'correct' && file === null)) {
      setMissing(true);
      return;
    }
    action.mutate();
  };

  return (
    <FormDialog
      title={label(which, { mg: target.mg })}
      submitLabel={label(`${which}Submit`)}
      pending={action.isPending}
      error={action.error}
      fields={['reason', 'file']}
      onSubmit={submit}
      onClose={onClose}
    >
      <Text size="sm">{label(`${which}Confirm`, { mg: target.mg })}</Text>
      {which === 'approve' && target.paid === false && (
        <Alert color="clay" variant="light">
          {label('unpaid')}
        </Alert>
      )}
      {which === 'correct' && (
        <FileInput
          label={label('correctFile')}
          accept="application/pdf,.pdf"
          aria-required
          clearable
          value={file}
          onChange={(value) => {
            setFile(value);
            setMissing(false);
          }}
          error={missing && file === null ? t('errors.required') : errors.file?.join(' ')}
        />
      )}
      {showReason && (
        <Textarea
          label={label(which === 'approve' ? 'unpaidReason' : 'reason')}
          description={
            which === 'approve' && target.paid === null ? label('unpaidHint') : undefined
          }
          aria-required={needsReason || undefined}
          autosize
          minRows={2}
          maxLength={which === 'reject' ? 500 : 300}
          value={reason}
          error={
            missing && needsReason && reason.trim() === ''
              ? t('errors.required')
              : errors.reason?.join(' ')
          }
          onChange={(event) => {
            setReason(event.currentTarget.value);
            setMissing(false);
          }}
          data-autofocus
        />
      )}
    </FormDialog>
  );
}

export function FinalActions({
  target,
  issued,
  waiting,
  onDone,
}: {
  target: FinalTarget;
  /** Issued: only a corrected copy. */
  issued: boolean;
  /** At final approval: approve or send back. */
  waiting: boolean;
  onDone: (message: string) => void;
}) {
  const { t } = useTranslation();
  const [open, setOpen] = useState<Which | null>(null);
  const label = (name: string) => t(`soil.final.${name}`);

  return (
    <>
      {waiting && (
        <>
          <Button mih={44} color="green" onClick={() => setOpen('approve')}>
            {label('approveButton')}
          </Button>
          <Button mih={44} variant="default" color="clay" onClick={() => setOpen('reject')}>
            {label('rejectButton')}
          </Button>
        </>
      )}
      {issued && (
        <Button mih={44} variant="default" onClick={() => setOpen('correct')}>
          {label('correctButton')}
        </Button>
      )}
      {open && (
        <FinalDialog which={open} target={target} onDone={onDone} onClose={() => setOpen(null)} />
      )}
    </>
  );
}
