// «لوحة الحوض» (old tankBoard): the age groups still in the tank or in work. Due ones —
// on or past their crush date, or opened early — come first; late ones are marked.
import { Badge, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import type { ConcreteBoardItem } from '@/api/generated/model';
import { useConcreteTankBoard } from '@/api/generated/concrete/concrete';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';

import { StatusBadge } from './AgesPanel';
import classes from './concrete.module.css';
import { pourPath } from './shared';

function Item({ item }: { item: ConcreteBoardItem }) {
  const { t } = useTranslation();
  return (
    <li className={classes.card} data-late={item.overdue || undefined}>
      <div className={classes.head}>
        <Link to={pourPath(item.pour)} className={adminClasses.link}>
          <bdi dir="ltr">{item.code || item.ref}</bdi>
        </Link>
        <strong>{t('concrete.ages.title', { age: item.age })}</strong>
        <StatusBadge status={item.status} />
        {item.overdue && <Badge color="red">{t('concrete.board.late')}</Badge>}
        {item.early && <Badge color="orange">{t('concrete.ages.early')}</Badge>}
      </div>
      <Text size="sm">
        <bdi>{item.customer_name}</bdi> — {item.project_text || '—'}
      </Text>
      <Text size="sm" c="dimmed">
        {t('concrete.ages.crushDate')}: <bdi dir="ltr">{item.crush_date}</bdi> —{' '}
        {item.extracted_at ? t('concrete.board.extracted') : t('concrete.board.inTank')} —{' '}
        {t('concrete.ages.crushed', { done: item.crushed, total: item.count })}
      </Text>
    </li>
  );
}

function Lane({ title, items }: { title: string; items: ConcreteBoardItem[] }) {
  const { t } = useTranslation();
  return (
    <section className={classes.panel} aria-label={title}>
      <h3 className={classes.panelTitle}>
        {title} ({items.length})
      </h3>
      {items.length === 0 ? (
        <Text c="dimmed">{t('concrete.board.none')}</Text>
      ) : (
        <ul className={classes.cards}>
          {items.map((item) => (
            <Item key={`${String(item.pour)}-${String(item.age)}`} item={item} />
          ))}
        </ul>
      )}
    </section>
  );
}

export function TankBoardPage() {
  const { t } = useTranslation();
  const { data, error } = useConcreteTankBoard({ query: { staleTime: 0 } });
  if (!data) return <QueryPending error={error} />;
  return (
    <div className={classes.page}>
      <Lane title={t('concrete.board.due')} items={data.due} />
      <Lane title={t('concrete.board.upcoming')} items={data.upcoming} />
    </div>
  );
}
