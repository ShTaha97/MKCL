// «الاعتماد النهائي» (finalCard, D-139 #8): the soil reports waiting for final approval,
// those sent back, and those issued. Each card shows payment, the writer, writing time
// against the due date, returns and the days from registration to the site visit.
import { Badge, Button, SegmentedControl, Text } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import type { SoilFinalCard, SoilFinalQueueState } from '@/api/generated/model';
import { useSoilFinalQueue } from '@/api/generated/soil/soil';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { useCan } from '@/features/master/shared';
import { formatDateTime } from '@/i18n/format';

import { projectPath, useRefreshSoil } from '../shared';
import { TrialBadge } from '../StageBadge';
import { FinalActions } from './FinalActions';
import classes from './office.module.css';
import { versionUrl } from './officeShared';

const STATES: SoilFinalQueueState[] = ['wait', 'rejected', 'issued'];

/** Hours under two days, else days: the key and its count. */
function duration(seconds: number): [string, number] {
  const hours = Math.round(seconds / 3600);
  return hours < 48 ? ['soil.final.hours', hours] : ['soil.final.days', Math.round(hours / 24)];
}

function withCount([key, count]: [string, number]): [string, { count: number }] {
  return [key, { count }];
}

/** The stamped copy the QR opens: read from the project only when asked for. */
function StampedCopy({ id, mg, served }: { id: number; mg: string; served: number | null }) {
  const { t } = useTranslation();
  if (served === null) return null;
  return (
    <Button
      component="a"
      href={versionUrl(id, served, true)}
      mih={44}
      aria-label={t('soil.final.downloadOf', { mg })}
    >
      {t('soil.final.download', { number: served })}
    </Button>
  );
}

function Card({ card, onDone }: { card: SoilFinalCard; onDone: (message: string) => void }) {
  const { t } = useTranslation();
  const can = useCan();
  const label = (name: string, options: Record<string, unknown> = {}) =>
    t(`soil.final.${name}`, options);
  const money = can('lab.money.view');
  const facts: [string, string][] = [
    [label('customer'), card.customer_name],
    [label('place'), [card.district, card.plot_number].filter(Boolean).join(' · ')],
    [label('building'), card.building_type],
    [label('office'), card.office_name || card.party_name],
    [label('writer'), card.writer_name],
  ];

  return (
    <article className={classes.card} aria-labelledby={`final-${String(card.id)}`}>
      <div className={classes.cardHead}>
        <h3 id={`final-${String(card.id)}`} className={classes.cardTitle}>
          <Link to={projectPath(card.id)} className={adminClasses.link}>
            <bdi dir="ltr">{card.mg}</bdi>
          </Link>
        </h3>
        {card.is_trial && <TrialBadge />}
        {money && (
          <Badge color={card.paid ? 'green' : 'clay'} variant="light" tt="none">
            {card.pay_status
              ? t(`soil.pay.${card.pay_status}`)
              : label(card.paid ? 'paidBadge' : 'unpaidBadge')}
          </Badge>
        )}
        {card.late !== null && (
          <Badge color={card.late ? 'clay' : 'green'} variant="light" tt="none">
            {card.late ? label('late') : label('onTime')}
          </Badge>
        )}
        <Badge color={card.returns > 0 ? 'clay' : 'gray'} variant="light" tt="none">
          {label('returns', { count: card.returns })}
        </Badge>
      </div>
      <dl className={adminClasses.facts}>
        {facts
          .filter(([, value]) => value)
          .map(([name, value]) => (
            <div key={name}>
              <dt>{name}</dt>
              <dd>
                <bdi>{value}</bdi>
              </dd>
            </div>
          ))}
        {card.writing_seconds !== null && (
          <div>
            <dt>{label('writing')}</dt>
            <dd className="num">
              {t(...withCount(duration(card.writing_seconds)))}
              {card.due && (
                <>
                  {' '}
                  ({label('due')} <bdi dir="ltr">{card.due}</bdi>)
                </>
              )}
            </dd>
          </div>
        )}
        {card.days_to_site !== null && (
          <div>
            <dt>{label('toSite')}</dt>
            <dd className="num">{label('daysCount', { count: card.days_to_site })}</dd>
          </div>
        )}
        {money && card.price && (
          <div>
            <dt>{t('soil.form.price')}</dt>
            <dd className="num">
              <bdi dir="ltr">{card.price}</bdi>
            </dd>
          </div>
        )}
        {card.issued_at && (
          <div>
            <dt>{label('issuedAt')}</dt>
            <dd className="num">
              <bdi dir="ltr">{formatDateTime(new Date(card.issued_at))}</bdi>
            </dd>
          </div>
        )}
      </dl>
      {card.final_reject_reason && card.state === 'rejected' && (
        <Text size="sm" className={classes.reason}>
          {label('rejectedFor')}: {card.final_reject_reason}
        </Text>
      )}
      {card.unpaid_reason && (
        <Text size="sm" className={classes.reason}>
          {label('unpaidReason')}: {card.unpaid_reason}
        </Text>
      )}
      <div className={classes.toolbar}>
        <Button component={Link} to={projectPath(card.id)} variant="default" mih={44}>
          {label('open')}
        </Button>
        <FinalActions
          target={{ id: card.id, mg: card.mg, paid: money ? card.paid : null }}
          waiting={card.state === 'wait'}
          issued={card.state === 'issued'}
          onDone={onDone}
        />
        {card.state === 'issued' && (
          <StampedCopy id={card.id} mg={card.mg} served={card.served_number} />
        )}
      </div>
    </article>
  );
}

export function FinalPage() {
  const { t } = useTranslation();
  const refresh = useRefreshSoil();
  const [state, setState] = useState<SoilFinalQueueState>('wait');
  const [message, setMessage] = useState('');
  const { data, error } = useSoilFinalQueue({ state });
  const done = (text: string) => {
    setMessage(text);
    void refresh();
  };

  return (
    <div className={adminClasses.page}>
      <div className={adminClasses.toolbar}>
        <SegmentedControl
          className={adminClasses.segments}
          aria-label={t('soil.final.queue')}
          value={state}
          onChange={(value) => {
            setMessage('');
            setState(value);
          }}
          data={STATES.map((value) => ({ value, label: t(`soil.final.states.${value}`) }))}
        />
      </div>
      <Text role="status" c="green" fw={500}>
        {message}
      </Text>
      {data === undefined ? (
        <QueryPending error={error} />
      ) : data.length === 0 ? (
        <Text c="dimmed">{t(`soil.final.empty.${state}`)}</Text>
      ) : (
        <div className={classes.cards}>
          {data.map((card) => (
            <Card key={card.id} card={card} onDone={done} />
          ))}
        </div>
      )}
    </div>
  );
}
