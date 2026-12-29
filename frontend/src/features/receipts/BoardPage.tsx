// «توزيع الاستلامات» (old rcvBoard, D-130 buttons, no drag): one section per day with the
// lanes «غير موزع» and one per technician; the system's suggestions with «تطبيق كل
// الاقتراحات»; per request the technician, urgent, «استثناء — اليوم» with a reason, the day,
// and the summary confirmation. Requests that wait for the decision open the decision dialog.
import { Alert, Badge, Button, Select, Text } from '@mantine/core';
import { IconRefresh } from '@tabler/icons-react';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import type { Board, BoardReceipt, Receipt } from '@/api/generated/model';
import {
  receiptsAssign,
  receiptsBoardApply,
  receiptsConfirmSummary,
  receiptsSchedule,
  useReceiptsBoard,
  useReceiptsList,
} from '@/api/generated/receipts/receipts';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { errorMessage } from '@/i18n/errors';

import { TextDialog } from '../soil/TextDialog';
import { ComparisonBadges, TrialBadge } from './Badges';
import { DecisionDialog } from './DecisionDialog';
import classes from './receipts.module.css';
import { addDays, receiptPath, requiredError, useDayText, useRefreshReceipts } from './shared';

type Run = (action: () => Promise<unknown>) => void;

function Card({
  receipt,
  board,
  run,
  onException,
}: {
  receipt: BoardReceipt;
  board: Board;
  run: Run;
  onException: (receipt: BoardReceipt) => void;
}) {
  const { t } = useTranslation();
  const dayText = useDayText();
  const label = (name: string, options: Record<string, unknown> = {}) =>
    t(`receipts.board.${name}`, options);
  const now = board.today;
  const late = receipt.visit_date < now;
  const days = [...new Set([now, addDays(now, 1), addDays(now, 2), receipt.visit_date])].sort();
  const name = `${receipt.letter_number} — ${receipt.client_name}`;

  return (
    <li className={classes.item} data-alert={late || receipt.urgent || undefined} aria-label={name}>
      <div className={classes.itemHead}>
        <Link to={receiptPath(receipt.id)} className={adminClasses.link}>
          <bdi dir="ltr" className="num">
            {receipt.letter_number}
          </bdi>
        </Link>
        {receipt.is_trial && <TrialBadge />}
        {receipt.urgent && (
          <Badge color="clay" variant="light" tt="none">
            {t('receipts.urgent')}
          </Badge>
        )}
        {receipt.exception_reason && (
          <Badge color="sand" variant="light" tt="none">
            {label('exception')}
          </Badge>
        )}
        {late && (
          <Badge color="clay" variant="light" tt="none">
            {t('receipts.late')}
          </Badge>
        )}
        {!receipt.summary_confirmed && (
          <Badge color="sand" variant="light" tt="none">
            {t('receipts.summaryUnconfirmed')}
          </Badge>
        )}
        {receipt.state === 'new' && receipt.suggested_name && (
          <Badge color="oxford" variant="outline" tt="none">
            {label('suggested', { name: receipt.suggested_name })}
          </Badge>
        )}
      </div>
      <Text fw={500}>
        <bdi>{receipt.client_name}</bdi>
      </Text>
      <Text size="sm" c="dimmed">
        {receipt.district || '—'} — {t(`receipts.kinds.${receipt.kind}`)}
      </Text>
      {receipt.exception_reason && (
        <Text size="sm">{label('exceptionReason', { reason: receipt.exception_reason })}</Text>
      )}
      <div className={classes.itemActions}>
        {receipt.summary_confirmed ? (
          <Select
            aria-label={`${label('technician')}: ${receipt.letter_number}`}
            placeholder={label('pickTechnician')}
            size="md"
            w={190}
            clearable
            value={receipt.technician === null ? null : String(receipt.technician)}
            data={board.technicians.map((tech) => ({ value: String(tech.id), label: tech.name }))}
            onChange={(value) =>
              run(() => receiptsAssign(receipt.id, { technician: value ? Number(value) : null }))
            }
            comboboxProps={{ hideDetached: false }}
          />
        ) : (
          <Button
            mih={44}
            variant="light"
            onClick={() => run(() => receiptsConfirmSummary(receipt.id))}
          >
            {t('receipts.detail.confirmSummary')}
          </Button>
        )}
        <Select
          aria-label={`${label('day')}: ${receipt.letter_number}`}
          size="md"
          w={170}
          allowDeselect={false}
          value={receipt.visit_date}
          data={days.map((day) => ({ value: day, label: dayText(day, now) }))}
          onChange={(value) => {
            if (value && value !== receipt.visit_date) {
              run(() => receiptsSchedule(receipt.id, { day: value }));
            }
          }}
          comboboxProps={{ hideDetached: false }}
        />
        <Button
          mih={44}
          variant={receipt.urgent ? 'filled' : 'default'}
          color={receipt.urgent ? 'clay' : undefined}
          aria-label={`${receipt.urgent ? label('notUrgent') : label('urgent')}: ${receipt.letter_number}`}
          onClick={() => run(() => receiptsSchedule(receipt.id, { urgent: !receipt.urgent }))}
        >
          {receipt.urgent ? label('notUrgent') : label('urgent')}
        </Button>
        {receipt.visit_date > now && (
          <Button
            mih={44}
            variant="subtle"
            aria-label={`${label('today')}: ${receipt.letter_number}`}
            onClick={() => onException(receipt)}
          >
            {label('today')}
          </Button>
        )}
      </div>
    </li>
  );
}

function Lane({
  title,
  receipts,
  ...props
}: {
  title: string;
  receipts: BoardReceipt[];
  board: Board;
  run: Run;
  onException: (receipt: BoardReceipt) => void;
}) {
  const { t } = useTranslation();
  // Urgent first, then by district (the server's order).
  const sorted = [...receipts].sort((a, b) => Number(b.urgent) - Number(a.urgent));
  return (
    <section className={classes.lane} aria-label={title}>
      <div className={classes.laneHead}>
        <h4 className={classes.laneTitle}>
          <bdi>{title}</bdi>
        </h4>
        <Badge variant="light" tt="none" className="num">
          {t('receipts.board.count', { count: receipts.length })}
        </Badge>
      </div>
      {sorted.length === 0 ? (
        <Text c="dimmed" size="sm" p="sm">
          {t('receipts.board.emptyLane')}
        </Text>
      ) : (
        <ul className={classes.items}>
          {sorted.map((receipt) => (
            <Card key={receipt.id} receipt={receipt} {...props} />
          ))}
        </ul>
      )}
    </section>
  );
}

function Waiting({ onDecide }: { onDecide: (receipt: Receipt) => void }) {
  const { t } = useTranslation();
  const { data } = useReceiptsList({ state: 'visited' }, { query: { staleTime: 0 } });
  const rows = data?.results ?? [];
  if (rows.length === 0) return null;
  return (
    <section className={adminClasses.sheet} aria-labelledby="receipts-waiting">
      <div className={adminClasses.section}>
        <h3 id="receipts-waiting" className={adminClasses.heading}>
          {t('receipts.board.waitingDecision', { count: data?.count ?? rows.length })}
        </h3>
        <ul className={classes.items}>
          {rows.map((receipt) => (
            <li
              key={receipt.id}
              className={classes.item}
              data-alert={receipt.danger || undefined}
              aria-label={`${receipt.letter_number} — ${receipt.client_name}`}
            >
              <div className={classes.itemHead}>
                <Link to={receiptPath(receipt.id)} className={adminClasses.link}>
                  <bdi dir="ltr" className="num">
                    {receipt.letter_number}
                  </bdi>
                </Link>
                {receipt.is_trial && <TrialBadge />}
                <bdi>{receipt.client_name}</bdi>
                <ComparisonBadges receipt={receipt} />
              </div>
              <div className={classes.itemActions}>
                <Button mih={44} onClick={() => onDecide(receipt)}>
                  {t('receipts.detail.decide')}
                </Button>
              </div>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

export function BoardPage() {
  const { t } = useTranslation();
  const dayText = useDayText();
  const refresh = useRefreshReceipts();
  const [message, setMessage] = useState('');
  const [exception, setException] = useState<BoardReceipt | null>(null);
  const [deciding, setDeciding] = useState<Receipt | null>(null);
  const { data: board, error, refetch, isFetching } = useReceiptsBoard({ query: { staleTime: 0 } });
  const label = (name: string, options: Record<string, unknown> = {}) =>
    t(`receipts.board.${name}`, options);

  const action = useMutation({
    mutationFn: (fn: () => Promise<unknown>) => fn(),
    onMutate: () => setMessage(''),
    onSuccess: async () => {
      setMessage(label('changed'));
      await refresh();
    },
  });
  const apply = useMutation({
    mutationFn: () => receiptsBoardApply({}),
    onMutate: () => setMessage(''),
    onSuccess: async (result) => {
      setMessage(label('applied', { count: result.assigned }));
      await refresh();
    },
  });
  const run: Run = (fn) => {
    apply.reset();
    action.mutate(fn);
  };
  const failed = action.error ?? apply.error;
  const done = (text: string) => {
    setMessage(text);
    void refresh();
  };
  const suggested = (board?.days ?? []).flatMap((day) =>
    day.receipts.filter((receipt) => receipt.state === 'new' && receipt.suggested !== null),
  ).length;

  return (
    <div className={classes.page}>
      <div className={adminClasses.toolbar}>
        <Button
          variant="default"
          mih={44}
          leftSection={<IconRefresh size={18} aria-hidden="true" />}
          loading={isFetching}
          onClick={() => void refetch()}
        >
          {label('refresh')}
        </Button>
        {board && suggested > 0 && (
          <div className={adminClasses.end}>
            <Button mih={44} loading={apply.isPending} onClick={() => apply.mutate()}>
              {label('applyAll', { count: suggested })}
            </Button>
          </div>
        )}
      </div>
      {board && suggested > 0 && <p className={classes.hint}>{label('suggestHint')}</p>}
      <Text role="status" size="sm" c="green" fw={500}>
        {message}
      </Text>
      {failed ? (
        <Alert color="clay" variant="light" role="alert">
          {errorMessage(failed)}
        </Alert>
      ) : null}
      <Waiting onDecide={setDeciding} />
      {!board ? (
        <QueryPending error={error} />
      ) : (
        <>
          {board.technicians.length === 0 && (
            <Alert color="sand" variant="light">
              {label('noTechnicians')}
            </Alert>
          )}
          {board.days.map((day) => {
            const unassigned = day.receipts.filter((receipt) => receipt.technician === null);
            return (
              <section
                key={day.day}
                className={classes.day}
                aria-labelledby={`receipts-day-${day.day}`}
              >
                <h3 id={`receipts-day-${day.day}`} className={classes.dayHead}>
                  {dayText(day.day, board.today)}
                  <Text span size="sm" c="dimmed" className="num">
                    <bdi dir="ltr">{day.day}</bdi> —{' '}
                    {label('count', { count: day.receipts.length })}
                  </Text>
                </h3>
                {day.receipts.length === 0 ? (
                  <Text c="dimmed" size="sm">
                    {label('emptyDay')}
                  </Text>
                ) : (
                  <div className={classes.lanes}>
                    {unassigned.length > 0 && (
                      <Lane
                        title={label('unassigned')}
                        receipts={unassigned}
                        board={board}
                        run={run}
                        onException={setException}
                      />
                    )}
                    {board.technicians.map((tech) => (
                      <Lane
                        key={tech.id}
                        title={tech.name}
                        receipts={day.receipts.filter((receipt) => receipt.technician === tech.id)}
                        board={board}
                        run={run}
                        onException={setException}
                      />
                    ))}
                  </div>
                )}
              </section>
            );
          })}
        </>
      )}
      {exception && (
        <TextDialog
          title={label('todayTitle', { number: exception.letter_number })}
          label={label('todayReason')}
          description={label('todayHint')}
          submitLabel={label('todaySubmit')}
          field="today_reason"
          required
          run={(reason) =>
            reason
              ? receiptsSchedule(exception.id, { today_reason: reason })
              : Promise.reject(requiredError('today_reason'))
          }
          onDone={() => done(label('changed'))}
          onClose={() => setException(null)}
        />
      )}
      {deciding && (
        <DecisionDialog id={deciding.id} onDone={done} onClose={() => setDeciding(null)} />
      )}
    </div>
  );
}
