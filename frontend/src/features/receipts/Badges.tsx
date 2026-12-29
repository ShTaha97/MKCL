// The receipt's state and the visit's comparison chips (old rcvCmpHtml): match / deeper /
// shallow / bad, water, the spread flag, the bottom mismatch and the danger mark.
import { Badge, Group } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import type { Receipt } from '@/api/generated/model';

import { chosen, n2, type VisitInfo } from './shared';

const STATE_COLOURS: Record<string, string> = {
  new: 'gray',
  assigned: 'oxford',
  visited: 'sand',
  decided: 'oxford',
  approved: 'green',
};

export function StateBadge({ state }: { state: Receipt['state'] }) {
  const { t } = useTranslation();
  return (
    <Badge color={STATE_COLOURS[state] ?? 'gray'} variant="light" tt="none">
      {t(`receipts.states.${state}`)}
    </Badge>
  );
}

export function TrialBadge() {
  const { t } = useTranslation();
  return (
    <Badge color="sand" variant="outline" tt="none">
      {t('receipts.trial')}
    </Badge>
  );
}

/** A signed difference in metres: «+0.20» deeper, «−0.30» short. */
function signed(value: string | null): string {
  const number = Number(value ?? 0);
  if (!Number.isFinite(number)) return '';
  return `${number > 0 ? '+' : number < 0 ? '−' : ''}${n2(Math.abs(number))}`;
}

type Facts = Pick<Receipt, 'comparison' | 'difference' | 'danger' | 'wide' | 'mismatch' | 'base'>;

export function ComparisonBadges({
  receipt,
  visit = null,
}: {
  receipt: Facts;
  visit?: VisitInfo | null;
}) {
  const { t } = useTranslation();
  const comparison = chosen(receipt.comparison);
  if (!comparison) return null;
  const good = comparison === 'match' || comparison === 'deeper';

  return (
    <Group gap={6}>
      <Badge color={good ? 'green' : 'clay'} variant="light" tt="none">
        {t(`receipts.compare.${comparison}`, { diff: signed(receipt.difference) })}
      </Badge>
      {visit?.bottom === 'water' && (
        <Badge color="sand" variant="light" tt="none">
          {t('receipts.compare.water')}
        </Badge>
      )}
      {receipt.wide && (
        <Badge color="sand" variant="light" tt="none">
          {visit
            ? t('receipts.compare.wide', { spread: n2(visit.spread) })
            : t('receipts.compare.wideShort')}
        </Badge>
      )}
      {receipt.mismatch && (
        <Badge color="sand" variant="light" tt="none">
          {t('receipts.compare.mismatch', {
            bottom: t(`receipts.bases.${receipt.mismatch}`),
            base: t(`receipts.bases.${receipt.base}`),
          })}
        </Badge>
      )}
      {receipt.danger && (
        <Badge color="clay" variant="filled" tt="none">
          {t('receipts.compare.danger')}
        </Badge>
      )}
    </Group>
  );
}

export function DecisionBadge({
  receipt,
}: {
  receipt: Pick<Receipt, 'decision' | 'decision_auto'>;
}) {
  const { t } = useTranslation();
  const decision = chosen(receipt.decision);
  if (!decision) return null;
  const ok = decision === 'no_objection';
  return (
    <Badge color={ok ? 'green' : 'clay'} variant="light" tt="none">
      {receipt.decision_auto ? t('receipts.decisions.auto') : t(`receipts.decisions.${decision}`)}
    </Badge>
  );
}

export function PayBadge({ receipt }: { receipt: Pick<Receipt, 'pay_status' | 'is_paid'> }) {
  const { t } = useTranslation();
  if (!receipt.pay_status) return null;
  return (
    <Badge color={receipt.is_paid ? 'green' : 'clay'} variant="light" tt="none">
      {t(`receipts.pay.${receipt.pay_status}`)}
    </Badge>
  );
}
