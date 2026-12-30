// One level-receipt request (old rcvDetail): the summary and its confirmation, the schedule
// and technician, payment (only with `lab.money.view`), the site visit with its readings,
// chips and 8 photos, the decision, final approval or return, the letter, the re-receipt
// link both ways, the notes thread and the log.
import { Alert, Badge, Button, FileButton, Group, Select, Text } from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useLocation, useParams } from 'react-router';

import type { ReceiptDetail, ReceiptPayStatusEnum, TitleEnum } from '@/api/generated/model';
import {
  receiptsApprove,
  receiptsConfirmSummary,
  receiptsPayment,
  receiptsRecheck,
  receiptsReturn,
  receiptsUpdate,
  useReceiptsRetrieve,
} from '@/api/generated/receipts/receipts';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { Facts } from '@/features/master/Detail';
import { useCan } from '@/features/master/shared';
import { errorMessage } from '@/i18n/errors';
import { formatDateTime } from '@/i18n/format';
import { uploadFile } from '@/lib/upload';

import { TextDialog } from '../soil/TextDialog';
import { ComparisonBadges, DecisionBadge, StateBadge, TrialBadge } from './Badges';
import { DayLabel } from './DayLabel';
import { DecisionDialog } from './DecisionDialog';
import { Notes } from './Notes';
import classes from './receipts.module.css';
import {
  chosen,
  DIRECTIONS,
  eventsOf,
  FINAL,
  FINANCE,
  letterPath,
  MANAGE,
  MONEY,
  n2,
  PAY,
  PERFORM,
  READERS,
  RECEIPT_ROUTES,
  receiptPath,
  REGISTER,
  TITLES,
  today,
  useRefreshReceipts,
  visitOf,
  visitPath,
  type VisitInfo,
} from './shared';

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section className={adminClasses.sheet} aria-labelledby={id}>
      <div className={adminClasses.section}>
        <h3 id={id} className={adminClasses.heading}>
          {title}
        </h3>
        {children}
      </div>
    </section>
  );
}

const READING: Record<(typeof DIRECTIONS)[number], keyof VisitInfo> = {
  N: 'reading_n',
  S: 'reading_s',
  E: 'reading_e',
  W: 'reading_w',
};

function VisitBlock({ receipt, visit }: { receipt: ReceiptDetail; visit: VisitInfo }) {
  const { t } = useTranslation();
  const label = (name: string, options: Record<string, unknown> = {}) =>
    t(`receipts.visit.${name}`, options);
  const repl = receipt.kind === 'repl';
  const street = t(`receipts.streets.${visit.street}`);
  const readings = DIRECTIONS.map(
    (side) => `${t(`receipts.directions.${side}`)} ${n2(visit[READING[side]])}`,
  ).join(' · ');

  return (
    <Section id="receipt-visit" title={label('title')}>
      <Facts
        items={[
          {
            label: repl ? label('pitLevel') : label('level'),
            value: label('levelValue', { value: n2(visit.level), street }),
          },
          ...(repl
            ? [
                {
                  label: label('after'),
                  value: label('levelValue', { value: n2(visit.after), street }),
                },
              ]
            : []),
          { label: label('readings'), value: readings },
          { label: label('spread'), value: label('meters', { value: n2(visit.spread) }) },
          { label: label('required'), value: label('meters', { value: n2(receipt.depth) }) },
          { label: label('bottom'), value: t(`receipts.bottoms.${visit.bottom}`) },
          { label: label('by'), value: visit.by_name },
          { label: label('at'), value: formatDateTime(new Date(visit.at)), ltr: true },
          { label: label('note'), value: visit.note },
        ]}
      />
      <ComparisonBadges receipt={receipt} visit={visit} />
      {receipt.photos.length > 0 && (
        <>
          <Text fw={600} mt="md" mb="xs">
            {label('photos', { count: receipt.photos.length })}
          </Text>
          <div className={classes.gallery}>
            {receipt.photos.map((photo) => (
              <figure key={photo.id}>
                <a href={photo.url} target="_blank" rel="noreferrer">
                  <img src={photo.url} alt={t(`receipts.slots.${photo.slot}`)} loading="lazy" />
                </a>
                <figcaption>{t(`receipts.slots.${photo.slot}`)}</figcaption>
              </figure>
            ))}
          </div>
        </>
      )}
    </Section>
  );
}

function Payment({
  receipt,
  onDone,
}: {
  receipt: ReceiptDetail;
  onDone: (message: string) => void;
}) {
  const { t } = useTranslation();
  const can = useCan();
  const label = (name: string) => t(`receipts.detail.${name}`);
  const may = can(MONEY) && (can(REGISTER) || can(FINANCE));
  const change = useMutation({
    mutationFn: (pay_status: ReceiptPayStatusEnum) => receiptsPayment(receipt.id, { pay_status }),
    onSuccess: () => onDone(label('paymentSaved')),
  });
  if (!receipt.pay_status) return null;

  return (
    <div>
      {may ? (
        <Select
          label={label('payment')}
          description={label('paymentAudit')}
          allowDeselect={false}
          w={280}
          value={receipt.pay_status}
          disabled={change.isPending}
          onChange={(value) => {
            if (value && value !== receipt.pay_status) {
              change.mutate(value);
            }
          }}
          error={change.error ? errorMessage(change.error) : undefined}
          data={PAY.map((value) => ({ value, label: t(`receipts.pay.${value}`) }))}
          comboboxProps={{ hideDetached: false }}
        />
      ) : (
        <Group gap="xs">
          <Text fw={500}>{label('payment')}:</Text>
          <Badge color={receipt.is_paid ? 'green' : 'clay'} variant="light" tt="none">
            {t(`receipts.pay.${receipt.pay_status}`)}
          </Badge>
        </Group>
      )}
      {receipt.is_paid === false && (
        <Text size="sm" c="clay" mt={4}>
          {label('draftUntilPaid')}
        </Text>
      )}
    </div>
  );
}

function Header({
  receipt,
  onDone,
  message,
}: {
  receipt: ReceiptDetail;
  onDone: (message: string) => void;
  message: string;
}) {
  const { t } = useTranslation();
  const can = useCan();
  const label = (name: string, options: Record<string, unknown> = {}) =>
    t(`receipts.detail.${name}`, options);
  const approved = receipt.state === 'approved';
  const editable = can(REGISTER) && !approved;
  const now = today();
  const confirm = useMutation({
    mutationFn: () => receiptsConfirmSummary(receipt.id),
    onSuccess: () => onDone(label('confirmed')),
  });
  const update = useMutation({
    mutationFn: async (change: { title?: TitleEnum; file?: File }) => {
      if (change.file) {
        const kind = change.file.type === 'application/pdf' ? 'pdf' : 'image';
        const stored = await uploadFile(change.file, { kind });
        return receiptsUpdate(receipt.id, { external_file: stored });
      }
      return receiptsUpdate(receipt.id, { title: change.title as TitleEnum });
    },
    onSuccess: () => onDone(label('saved')),
  });
  const failed = confirm.error ?? update.error;
  const place = label('place', {
    plot: receipt.plot_number || '—',
    plan: receipt.plan || '—',
    district: receipt.district || '—',
  });
  const report = [
    receipt.report_ref,
    receipt.office_name,
    receipt.source === 'external' ? label('external') : '',
  ]
    .filter(Boolean)
    .join(' — ');

  return (
    <div className={adminClasses.sheet}>
      <div className={adminClasses.section}>
        <div className={adminClasses.tags}>
          <h2 className={adminClasses.title}>
            <bdi dir="ltr">{receipt.letter_number}</bdi>
          </h2>
          <Badge variant="outline" tt="none" className="num">
            <bdi dir="ltr">{receipt.number}</bdi>
          </Badge>
          <Text fw={500}>{t(`receipts.kinds.${receipt.kind}`)}</Text>
          <StateBadge state={receipt.state} />
          {receipt.is_trial && <TrialBadge />}
          {receipt.urgent && (
            <Badge color="clay" variant="light" tt="none">
              {t('receipts.urgent')}
            </Badge>
          )}
        </div>
        {(receipt.parent !== null || receipt.child !== null) && (
          <Group gap="md" mt="xs">
            {receipt.parent !== null && (
              <Link to={receiptPath(receipt.parent)} className={adminClasses.link}>
                {label('parent')}
              </Link>
            )}
            {receipt.child !== null && (
              <Link to={receiptPath(receipt.child)} className={adminClasses.link}>
                {label('child')}
              </Link>
            )}
          </Group>
        )}
        <Facts
          items={[
            {
              label: label('client'),
              value: `${t(`receipts.titles.${String(receipt.title)}`)}: ${receipt.client_name}`,
            },
            { label: label('phone'), value: receipt.phone, ltr: true },
            { label: label('location'), value: place },
            { label: label('report'), value: report },
            { label: label('source'), value: t(`receipts.sources.${receipt.source}`) },
            {
              label: label('day'),
              value: <DayLabel day={receipt.visit_date} now={now} />,
            },
            {
              label: label('technician'),
              value: receipt.technician_name || label('noTechnician'),
            },
            {
              label: label('exception'),
              value: receipt.exception_reason,
            },
            { label: label('note'), value: receipt.note },
            {
              label: label('created'),
              value: formatDateTime(new Date(receipt.created_at)),
              ltr: true,
            },
          ]}
        />
        <p className={classes.summary}>
          {t('receipts.summaryText', {
            depth: n2(receipt.depth),
            bearing: n2(receipt.bearing),
            base: t(`receipts.bases.${receipt.base}`),
          })}
        </p>
        {!receipt.summary_confirmed && (
          <Group gap="sm" mt="xs">
            <Badge color="sand" variant="light" tt="none" size="lg">
              {t('receipts.summaryUnconfirmed')}
            </Badge>
            {can(MANAGE) && (receipt.state === 'new' || receipt.state === 'assigned') && (
              <Button mih={44} loading={confirm.isPending} onClick={() => confirm.mutate()}>
                {label('confirmSummary')}
              </Button>
            )}
          </Group>
        )}
        <Group mt="md" gap="md" align="flex-end">
          <Payment receipt={receipt} onDone={onDone} />
          {editable && (
            <Select
              label={label('addressee')}
              allowDeselect={false}
              w={160}
              value={String(receipt.title)}
              onChange={(value) => {
                if (value && Number(value) !== receipt.title) {
                  update.mutate({ title: Number(value) as TitleEnum });
                }
              }}
              data={TITLES.map((value) => ({
                value: String(value),
                label: t(`receipts.titles.${String(value)}`),
              }))}
              comboboxProps={{ hideDetached: false }}
            />
          )}
          {receipt.external_file && (
            <Button
              component="a"
              href={`/api/v1/receipts/${String(receipt.id)}/external/`}
              target="_blank"
              rel="noreferrer"
              variant="default"
              mih={44}
            >
              {label('externalOpen')}
            </Button>
          )}
          {editable && receipt.source === 'external' && !receipt.external_file && (
            <FileButton
              accept="application/pdf,image/*"
              onChange={(file) => {
                if (file) update.mutate({ file });
              }}
            >
              {(props) => (
                <Button {...props} variant="default" mih={44} loading={update.isPending}>
                  {label('externalUpload')}
                </Button>
              )}
            </FileButton>
          )}
        </Group>
        {failed ? (
          <Alert color="clay" variant="light" mt="sm" role="alert">
            {errorMessage(failed)}
          </Alert>
        ) : null}
        <Text role="status" c="green" fw={500} mt={message ? 'sm' : 0}>
          {message}
        </Text>
      </div>
    </div>
  );
}

type Dialog = 'decide' | 'return' | null;

function Actions({
  receipt,
  onDone,
}: {
  receipt: ReceiptDetail;
  onDone: (message: string) => void;
}) {
  const { t } = useTranslation();
  const can = useCan();
  const [dialog, setDialog] = useState<Dialog>(null);
  const label = (name: string, options: Record<string, unknown> = {}) =>
    t(`receipts.detail.${name}`, options);
  const approve = useMutation({
    mutationFn: () => receiptsApprove(receipt.id),
    onSuccess: () => onDone(label('approvedMessage')),
  });
  const recheck = useMutation({
    mutationFn: () => receiptsRecheck(receipt.id),
    onSuccess: (child) => onDone(label('recheckMessage', { number: child.letter_number })),
  });
  const failed = approve.error ?? recheck.error;
  const reader = READERS.some((code) => can(code));
  const decides = can(MANAGE) && receipt.state === 'visited';
  const finals = can(FINAL) && receipt.state === 'decided';
  const rechecks = can(REGISTER) && receipt.may_recheck;
  const visits = can(PERFORM) && receipt.state === 'assigned';

  if (!reader && !visits) return null;

  return (
    <Section id="receipt-actions" title={label('actions')}>
      {chosen(receipt.decision) && (
        <Group gap="sm" mb="sm">
          <DecisionBadge receipt={receipt} />
          {receipt.decided_by_name && (
            <Text size="sm" c="dimmed">
              <bdi>{receipt.decided_by_name}</bdi>
              {receipt.decided_at && (
                <>
                  {' · '}
                  <bdi dir="ltr">{formatDateTime(new Date(receipt.decided_at))}</bdi>
                </>
              )}
            </Text>
          )}
          {receipt.decision_reason && (
            <Text size="sm">
              {label('reason')}: <bdi>{receipt.decision_reason}</bdi>
            </Text>
          )}
        </Group>
      )}
      {receipt.return_reason && (
        <p className={classes.reason}>{label('returned', { reason: receipt.return_reason })}</p>
      )}
      {receipt.state === 'approved' && (
        <Text size="sm" mb="sm">
          {label('approvedBy', {
            name: receipt.approved_by_name,
            date: receipt.approved_at ? formatDateTime(new Date(receipt.approved_at)) : '',
          })}
        </Text>
      )}
      <Group gap="sm">
        {visits && (
          <Button component={Link} to={visitPath(receipt.id)} mih={44}>
            {label('openVisit')}
          </Button>
        )}
        {decides && (
          <Button mih={44} onClick={() => setDialog('decide')}>
            {label('decide')}
          </Button>
        )}
        {finals && (
          <>
            <Button
              mih={44}
              color="green"
              loading={approve.isPending}
              onClick={() => approve.mutate()}
            >
              {t('receipts.final.approve')}
            </Button>
            <Button mih={44} variant="default" onClick={() => setDialog('return')}>
              {t('receipts.final.return')}
            </Button>
          </>
        )}
        {reader && (
          <Button component={Link} to={letterPath(receipt.id)} variant="default" mih={44}>
            {receipt.state === 'approved' ? label('letter') : label('letterPreview')}
          </Button>
        )}
        {rechecks && (
          <Button
            mih={44}
            variant="light"
            color="clay"
            loading={recheck.isPending}
            onClick={() => recheck.mutate()}
          >
            {label('recheck')}
          </Button>
        )}
      </Group>
      {failed ? (
        <Alert color="clay" variant="light" mt="sm" role="alert">
          {errorMessage(failed)}
        </Alert>
      ) : null}
      {dialog === 'decide' && (
        <DecisionDialog id={receipt.id} onDone={onDone} onClose={() => setDialog(null)} />
      )}
      {dialog === 'return' && (
        <TextDialog
          title={t('receipts.final.returnTitle', { number: receipt.letter_number })}
          label={t('receipts.final.returnReason')}
          submitLabel={t('receipts.final.returnSubmit')}
          field="reason"
          required
          run={(reason) => receiptsReturn(receipt.id, { reason })}
          onDone={() => onDone(t('receipts.final.returned', { number: receipt.letter_number }))}
          onClose={() => setDialog(null)}
        />
      )}
    </Section>
  );
}

function Log({ receipt }: { receipt: ReceiptDetail }) {
  const { t } = useTranslation();
  const events = eventsOf(receipt.events);
  if (events.length === 0) return null;
  return (
    <Section id="receipt-log" title={t('receipts.detail.log')}>
      <ul className={classes.lines}>
        {events.map((event) => (
          <li key={event.id} className={classes.line}>
            <bdi>{event.text}</bdi>
            <span className={classes.when}>
              <bdi>{event.actor_name}</bdi> ·{' '}
              <bdi dir="ltr">{formatDateTime(new Date(event.at))}</bdi>
            </span>
          </li>
        ))}
      </ul>
    </Section>
  );
}

export function DetailPage() {
  const { t } = useTranslation();
  const can = useCan();
  const id = Number(useParams().id);
  const location = useLocation();
  const refresh = useRefreshReceipts();
  const initial = (location.state as { message?: string } | null)?.message ?? '';
  const [message, setMessage] = useState(initial);
  const { data, error } = useReceiptsRetrieve(id, { query: { staleTime: 0 } });
  const done = (text: string) => {
    setMessage(text);
    void refresh();
  };
  const reader = READERS.some((code) => can(code));
  const visit = data ? visitOf(data.visit) : null;

  return (
    <div className={classes.page}>
      <Link to={reader ? RECEIPT_ROUTES.list : RECEIPT_ROUTES.mine} className={adminClasses.link}>
        {reader ? t('receipts.detail.back') : t('receipts.mine.back')}
      </Link>
      {!data ? (
        <QueryPending error={error} />
      ) : (
        <>
          <Header key={data.id} receipt={data} onDone={done} message={message} />
          {visit && <VisitBlock receipt={data} visit={visit} />}
          <Actions receipt={data} onDone={done} />
          <Notes
            id={data.id}
            notes={data.notes}
            technician={!reader}
            onSent={() => done(t('receipts.notes.sent'))}
          />
          <Log receipt={data} />
        </>
      )}
    </div>
  );
}
