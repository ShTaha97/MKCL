// The level-receipts morning card on «لوحة اليوم» (old rcvMorning), for the distributor and
// the final approvers: today's visits, waiting for the decision, unassigned, late, and
// waiting for final approval. The server sends it only to them.
import { Text } from '@mantine/core';
import { IconRulerMeasure } from '@tabler/icons-react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import type { TodayCard } from '@/api/generated/model';
import adminClasses from '@/features/admin/admin.module.css';
import { useCan } from '@/features/master/shared';

import classes from './receipts.module.css';
import { FINAL, MANAGE, RECEIPT_ROUTES } from './shared';

const COUNTS = ['today', 'waiting_decision', 'unassigned', 'late', 'waiting_final'] as const;
/** Shown only when above zero, as in the old card. */
const OPTIONAL = new Set<string>(['unassigned', 'late']);

export function MorningCard({ card }: { card: TodayCard }) {
  const { t } = useTranslation();
  const can = useCan();
  const data = card.data ?? {};
  const count = (name: string) => {
    const value = data[name];
    return typeof value === 'number' ? value : 0;
  };
  const link = can(MANAGE)
    ? RECEIPT_ROUTES.board
    : can(FINAL)
      ? RECEIPT_ROUTES.final
      : RECEIPT_ROUTES.list;

  return (
    <section className={classes.morning} aria-labelledby="receipts-morning">
      <IconRulerMeasure size={22} aria-hidden="true" />
      <Link id="receipts-morning" to={link} className={adminClasses.link}>
        <Text span fw={700}>
          {t('receipts.morning.title')}
        </Text>
      </Link>
      {COUNTS.filter((name) => !OPTIONAL.has(name) || count(name) > 0).map((name) => (
        <Text
          key={name}
          span
          className="num"
          fw={name === 'late' ? 700 : 500}
          c={name === 'late' ? 'clay' : undefined}
        >
          {t(`receipts.morning.${name}`, { count: count(name) })}
        </Text>
      ))}
    </section>
  );
}
