// «اعتماد خطابات الاستلام» (old rcvFinalList, `lab.final_approve`): one card per decided
// request with its result, payment and decision. Approval never waits for payment (D-015):
// an unpaid letter stays a draft until it is paid. «إعادة للمهندس» needs a reason.
import { Button, Text } from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import type { Receipt } from '@/api/generated/model';
import {
  receiptsApprove,
  receiptsReturn,
  useReceiptsFinal,
} from '@/api/generated/receipts/receipts';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { errorMessage } from '@/i18n/errors';

import { TextDialog } from '../soil/TextDialog';
import { ComparisonBadges, DecisionBadge, PayBadge, TrialBadge } from './Badges';
import classes from './receipts.module.css';
import { letterPath, receiptPath, useRefreshReceipts } from './shared';

function Card({
  receipt,
  onDone,
  onReturn,
}: {
  receipt: Receipt;
  onDone: (message: string) => void;
  onReturn: (receipt: Receipt) => void;
}) {
  const { t } = useTranslation();
  const label = (name: string, options: Record<string, unknown> = {}) =>
    t(`receipts.final.${name}`, options);
  const approve = useMutation({
    mutationFn: () => receiptsApprove(receipt.id),
    onSuccess: () => onDone(label('approved', { number: receipt.letter_number })),
  });
  const titleId = `final-${String(receipt.id)}`;

  return (
    <li className={classes.card} aria-labelledby={titleId} data-alert={receipt.danger || undefined}>
      <div className={classes.cardHead}>
        <h3 id={titleId} className={classes.cardTitle}>
          <Link to={receiptPath(receipt.id)} className={adminClasses.link}>
            <bdi dir="ltr">{receipt.letter_number}</bdi>
          </Link>
        </h3>
        {receipt.is_trial && <TrialBadge />}
        <DecisionBadge receipt={receipt} />
        <PayBadge receipt={receipt} />
      </div>
      <Text fw={500}>
        {t(`receipts.titles.${String(receipt.title)}`)}: <bdi>{receipt.client_name}</bdi>
      </Text>
      <Text size="sm" c="dimmed">
        {t(`receipts.kinds.${receipt.kind}`)} — {receipt.district || '—'} —{' '}
        <bdi dir="ltr">{receipt.mg || receipt.number}</bdi>
        {receipt.technician_name && (
          <>
            {' — '}
            <bdi>{receipt.technician_name}</bdi>
          </>
        )}
      </Text>
      <ComparisonBadges receipt={receipt} />
      {receipt.is_paid === false && <p className={classes.reason}>{label('draftWarning')}</p>}
      {approve.error ? (
        <Text c="clay" size="sm" role="alert">
          {errorMessage(approve.error)}
        </Text>
      ) : null}
      <div className={adminClasses.tags}>
        <Button
          mih={44}
          color="green"
          loading={approve.isPending}
          aria-label={`${label('approve')}: ${receipt.letter_number}`}
          onClick={() => approve.mutate()}
        >
          {label('approve')}
        </Button>
        <Button
          mih={44}
          variant="default"
          aria-label={`${label('return')}: ${receipt.letter_number}`}
          onClick={() => onReturn(receipt)}
        >
          {label('return')}
        </Button>
        <Button component={Link} to={letterPath(receipt.id)} variant="subtle" mih={44}>
          {t('receipts.detail.letterPreview')}
        </Button>
      </div>
    </li>
  );
}

export function FinalPage() {
  const { t } = useTranslation();
  const refresh = useRefreshReceipts();
  const [message, setMessage] = useState('');
  const [returning, setReturning] = useState<Receipt | null>(null);
  const { data, error } = useReceiptsFinal({ query: { staleTime: 0 } });
  const done = (text: string) => {
    setMessage(text);
    void refresh();
  };

  return (
    <div className={classes.page}>
      <Text role="status" c="green" fw={500}>
        {message}
      </Text>
      {data === undefined ? (
        <QueryPending error={error} />
      ) : data.length === 0 ? (
        <Text c="dimmed">{t('receipts.final.empty')}</Text>
      ) : (
        <>
          <Text fw={600}>{t('receipts.final.count', { count: data.length })}</Text>
          <ul className={classes.cards}>
            {data.map((receipt) => (
              <Card key={receipt.id} receipt={receipt} onDone={done} onReturn={setReturning} />
            ))}
          </ul>
        </>
      )}
      {returning && (
        <TextDialog
          title={t('receipts.final.returnTitle', { number: returning.letter_number })}
          label={t('receipts.final.returnReason')}
          submitLabel={t('receipts.final.returnSubmit')}
          field="reason"
          required
          run={(reason) => receiptsReturn(returning.id, { reason })}
          onDone={() => done(t('receipts.final.returned', { number: returning.letter_number }))}
          onClose={() => setReturning(null)}
        />
      )}
    </div>
  );
}
