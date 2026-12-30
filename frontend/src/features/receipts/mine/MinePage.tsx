// «استلاماتي اليوم» (old rcvTech), on the technician's iPad: today's and late visits, urgent
// first, with the summary to check, a call button, the other office's report and
// «تسجيل الاستلام». Works offline: the last list read is kept on the device (D-125).
import { Alert, Badge, Button, Group, Text } from '@mantine/core';
import { IconFileText, IconPhone, IconRefresh } from '@tabler/icons-react';
import { useTranslation } from 'react-i18next';
import { Link, useLocation } from 'react-router';

import type { ReceiptDetail } from '@/api/generated/model';
import { QueryPending } from '@/features/admin/QueryPending';
import { SyncStatusBadge } from '@/features/offline/SyncStatusBadge';

import { TrialBadge } from '../Badges';
import classes from '../receipts.module.css';
import { n2, receiptPath, today, visitPath } from '../shared';
import { useMine, useVisitQueue, visitUrl } from './visitQueue';

function VisitCard({
  receipt,
  index,
  queuedVisit,
}: {
  receipt: ReceiptDetail;
  index: number;
  queuedVisit: boolean;
}) {
  const { t } = useTranslation();
  const label = (name: string, options: Record<string, unknown> = {}) =>
    t(`receipts.mine.${name}`, options);
  const late = receipt.visit_date < today();

  return (
    <li
      className={classes.card}
      data-alert={receipt.urgent || late || undefined}
      aria-label={`${receipt.letter_number} — ${receipt.client_name}`}
    >
      <div className={classes.cardHead}>
        <Text fw={700} size="xl" className="num">
          {String(index + 1)}
        </Text>
        <h3 className={classes.cardTitle}>
          <bdi dir="ltr">{receipt.letter_number}</bdi> — {t(`receipts.kinds.${receipt.kind}`)}
        </h3>
        {receipt.is_trial && <TrialBadge />}
        {receipt.urgent && (
          <Badge size="lg" color="clay" variant="light" tt="none">
            {t('receipts.urgent')}
          </Badge>
        )}
        {receipt.exception_reason && (
          <Badge size="lg" color="sand" variant="light" tt="none">
            {t('receipts.board.exception')}
          </Badge>
        )}
        {late && (
          <Badge size="lg" color="clay" variant="light" tt="none">
            {t('receipts.late')}
          </Badge>
        )}
        {queuedVisit && (
          <Badge size="lg" color="sand" variant="filled" tt="none">
            {label('queued')}
          </Badge>
        )}
      </div>
      <p className={classes.summary}>
        {t('receipts.summaryText', {
          depth: n2(receipt.depth),
          bearing: n2(receipt.bearing),
          base: t(`receipts.bases.${receipt.base}`),
        })}
      </p>
      <Text>
        {label('report')}: <bdi dir="ltr">{receipt.report_ref || '—'}</bdi>
        {receipt.office_name && (
          <>
            {' — '}
            <bdi>{receipt.office_name}</bdi>
          </>
        )}
      </Text>
      <Text size="lg" fw={600}>
        {t(`receipts.titles.${String(receipt.title)}`)}: <bdi>{receipt.client_name}</bdi>
      </Text>
      <Text>
        {t('receipts.detail.place', {
          plot: receipt.plot_number || '—',
          plan: receipt.plan || '—',
          district: receipt.district || '—',
        })}
      </Text>
      {receipt.note && (
        <Text c="clay">
          <bdi>{receipt.note}</bdi>
        </Text>
      )}
      <Group gap="sm">
        {receipt.phone && (
          <Button
            component="a"
            href={`tel:${receipt.phone.replace(/\s+/g, '')}`}
            variant="default"
            className={classes.big}
            leftSection={<IconPhone size={20} aria-hidden="true" />}
          >
            <bdi dir="ltr">{receipt.phone}</bdi>
          </Button>
        )}
        {receipt.external_file && (
          <Button
            component="a"
            href={`/api/v1/receipts/${String(receipt.id)}/external/`}
            target="_blank"
            rel="noreferrer"
            variant="default"
            className={classes.big}
            leftSection={<IconFileText size={20} aria-hidden="true" />}
          >
            {t('receipts.detail.externalOpen')}
          </Button>
        )}
        <Button
          component={Link}
          to={receiptPath(receipt.id)}
          variant="default"
          className={classes.big}
        >
          {label('notes', { count: receipt.notes.length })}
        </Button>
      </Group>
      <Button component={Link} to={visitPath(receipt.id)} className={classes.big} fullWidth>
        {queuedVisit ? label('openQueued') : label('record')}
      </Button>
    </li>
  );
}

export function MinePage() {
  const { t } = useTranslation();
  const location = useLocation();
  const items = useVisitQueue();
  const { list, offline, error, refetch, isFetching } = useMine();
  const message = (location.state as { message?: string } | null)?.message ?? '';
  const sent = new Set(items.filter((item) => !item.error).map((item) => item.url));
  const urgent = (list ?? []).filter((receipt) => receipt.urgent).length;

  return (
    <div className={classes.field}>
      <div className={classes.fieldHead}>
        <Button
          variant="default"
          className={classes.big}
          leftSection={<IconRefresh size={20} aria-hidden="true" />}
          loading={isFetching}
          onClick={() => void refetch()}
        >
          {t('receipts.board.refresh')}
        </Button>
        <SyncStatusBadge />
      </div>
      <Text role="status" c="green" fw={500}>
        {message}
      </Text>
      {!list ? (
        <QueryPending error={error} />
      ) : (
        <>
          {offline && (
            <Alert color="gray" variant="light">
              {t('receipts.mine.offlineCopy')}
            </Alert>
          )}
          {list.length === 0 ? (
            <Text c="dimmed" size="lg">
              {t('receipts.mine.empty')}
            </Text>
          ) : (
            <>
              <Text size="lg" fw={600}>
                {t('receipts.mine.summary', { count: list.length })}
                {urgent > 0 && ` ${t('receipts.mine.urgentCount', { count: urgent })}`}
              </Text>
              <ol className={classes.cards}>
                {list.map((receipt, index) => (
                  <VisitCard
                    key={receipt.id}
                    receipt={receipt}
                    index={index}
                    queuedVisit={sent.has(visitUrl(receipt.id))}
                  />
                ))}
              </ol>
            </>
          )}
        </>
      )}
    </div>
  );
}
