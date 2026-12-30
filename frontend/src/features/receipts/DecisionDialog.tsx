// «قرار المهندس» (old rcvDetail decision sheet): «لا مانع» / «يوجد مانع», a reason for an
// objection or for «لا مانع» despite danger, and the letter's wording, which must be edited
// when the decision differs from the comparison (D-143 #6). A bottom that differs from the
// report switches the template between soil and rock first.
import { Alert, Button, Group, Radio, Stack, Text, Textarea } from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import type { DecisionEnum, ReceiptDetail } from '@/api/generated/model';
import {
  receiptsDecide,
  receiptsSwitchBase,
  useReceiptsRetrieve,
} from '@/api/generated/receipts/receipts';
import { AdminDialog } from '@/features/admin/AdminDialog';
import { QueryPending } from '@/features/admin/QueryPending';
import { FormDialog } from '@/features/master/FormDialog';
import { codeMessage, errorMessage, fieldErrors } from '@/i18n/errors';

import { ComparisonBadges } from './Badges';
import { cleanText, expectedDecision, letterPath, n2, visitOf } from './shared';

interface DialogProps {
  onDone: (message: string) => void;
  onClose: () => void;
}

function DecisionForm({ receipt, onDone, onClose }: DialogProps & { receipt: ReceiptDetail }) {
  const { t } = useTranslation();
  const label = (name: string, options: Record<string, unknown> = {}) =>
    t(`receipts.decision.${name}`, options);
  const visit = visitOf(receipt.visit);
  const [decision, setDecision] = useState<DecisionEnum>(
    receipt.danger ? 'objection' : 'no_objection',
  );
  const [reason, setReason] = useState('');
  const [text, setText] = useState(receipt.letter_text);
  const [local, setLocal] = useState<{ reason?: string; text?: string }>({});
  const differs = decision !== expectedDecision(receipt.comparison);
  const needsReason = decision === 'objection' || receipt.danger;

  const switchBase = useMutation({
    mutationFn: () => receiptsSwitchBase(receipt.id),
    onSuccess: () => onDone(label('switched')),
  });
  const decide = useMutation({
    mutationFn: () =>
      receiptsDecide(receipt.id, {
        decision,
        reason: reason.trim(),
        letter_text: text,
      }),
    onSuccess: () => {
      onDone(label('saved', { number: receipt.letter_number }));
      onClose();
    },
  });
  const errors = fieldErrors(decide.error);

  const submit = () => {
    const found: { reason?: string; text?: string } = {};
    if (needsReason && !reason.trim()) found.reason = codeMessage('receipt_reason_required');
    if (differs && cleanText(text) === cleanText(receipt.generated_text)) {
      found.text = codeMessage('letter_text_edit_required');
    }
    setLocal(found);
    if (found.reason || found.text) return;
    decide.mutate();
  };

  return (
    <FormDialog
      title={label('title', { number: receipt.letter_number })}
      submitLabel={label('submit')}
      pending={decide.isPending}
      error={decide.error}
      fields={['reason', 'letter_text', 'decision']}
      onSubmit={submit}
      onClose={onClose}
    >
      <ComparisonBadges receipt={receipt} visit={visit} />
      {receipt.wide && visit && (
        <Alert color="sand" variant="light">
          {label('wideWarn', { spread: n2(visit.spread) })}
        </Alert>
      )}
      {receipt.danger && (
        <Alert color="clay" variant="light">
          {label(receipt.comparison === 'bad' ? 'dangerBad' : 'dangerShallow')}
        </Alert>
      )}
      {receipt.mismatch && (
        <Alert color="sand" variant="light" title={label('mismatchTitle')}>
          <Stack gap="xs">
            <Text size="sm">
              {label('mismatchText', {
                bottom: t(`receipts.bases.${receipt.mismatch}`),
                base: t(`receipts.bases.${receipt.base}`),
              })}
            </Text>
            {switchBase.error ? (
              <Text size="sm" c="clay" role="alert">
                {errorMessage(switchBase.error)}
              </Text>
            ) : null}
            <Group>
              <Button
                variant="default"
                mih={44}
                loading={switchBase.isPending}
                onClick={() => switchBase.mutate()}
              >
                {label('switch', { bottom: t(`receipts.bases.${receipt.mismatch}`) })}
              </Button>
            </Group>
          </Stack>
        </Alert>
      )}
      {receipt.return_reason && (
        <Text size="sm" c="clay">
          {label('returned', { reason: receipt.return_reason })}
        </Text>
      )}
      <Radio.Group
        label={label('choice')}
        value={decision}
        onChange={(value) => setDecision(value)}
        error={errors.decision?.join(' ')}
      >
        <Group mt={6} gap="lg">
          <Radio value="no_objection" label={t('receipts.decisions.no_objection')} />
          <Radio value="objection" label={t('receipts.decisions.objection')} />
        </Group>
      </Radio.Group>
      <Textarea
        label={needsReason ? label('reasonRequired') : label('reason')}
        aria-required={needsReason || undefined}
        autosize
        minRows={2}
        value={reason}
        error={local.reason ?? errors.reason?.join(' ')}
        onChange={(event) => setReason(event.currentTarget.value)}
      />
      {differs && (
        <Alert color="sand" variant="light">
          {label('differs')}
        </Alert>
      )}
      <Textarea
        label={label('text')}
        description={label('textHint')}
        autosize
        minRows={6}
        value={text}
        error={local.text ?? errors.letter_text?.join(' ')}
        onChange={(event) => setText(event.currentTarget.value)}
      />
      <Group gap="sm">
        <Button
          variant="subtle"
          mih={44}
          onClick={() => {
            setText(receipt.generated_text);
          }}
        >
          {label('resetText')}
        </Button>
        <Button component={Link} to={letterPath(receipt.id)} variant="subtle" mih={44}>
          {t('receipts.detail.letterPreview')}
        </Button>
      </Group>
    </FormDialog>
  );
}

/** The decision form for a request known by its id (the board), loaded fresh. */
export function DecisionDialog({ id, onDone, onClose }: DialogProps & { id: number }) {
  const { t } = useTranslation();
  const { data, error } = useReceiptsRetrieve(id, { query: { staleTime: 0 } });
  if (!data) {
    return (
      <AdminDialog title={t('receipts.decision.loading')} onClose={onClose}>
        <QueryPending error={error} />
      </AdminDialog>
    );
  }
  // A switched base changes the template: the form starts again from the new wording.
  return (
    <DecisionForm
      key={`${data.kind}-${data.comparison}-${data.letter_text}`}
      receipt={data}
      onDone={onDone}
      onClose={onClose}
    />
  );
}
