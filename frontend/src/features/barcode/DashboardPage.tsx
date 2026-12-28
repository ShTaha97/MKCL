// The barcode section's home (D-014, D-118 §10): reports per status, "my tasks", and the
// totals. Not polled (D-070): it is read again after every action and on reload.
import { Button, Group } from '@mantine/core';
import type { CSSProperties, ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { useBarcodeDashboard } from '@/api/generated/barcode/barcode';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import classes from '@/features/barcode/barcode.module.css';
import { BARCODE_ROUTES, DASHBOARD_STATUSES } from '@/features/barcode/shared';
import { useCan } from '@/features/master/shared';
import { formatNumber } from '@/i18n/format';
import { STATUS_COLOURS } from '@/shared/reportStatusColours';

interface CardProps {
  label: string;
  value: number;
  to?: string;
  className?: string | undefined;
  accent?: string;
}

function Card({ label, value, to, className, accent }: CardProps) {
  const style = accent ? ({ '--card-accent': accent } as CSSProperties) : undefined;
  const body: ReactNode = (
    <>
      <span className={classes.cardLabel}>{label}</span>
      <span className={`num ${classes.cardValue ?? ''}`}>{formatNumber(value)}</span>
    </>
  );
  const names = `${classes.card ?? ''} ${className ?? ''}`;
  return to ? (
    <Link to={to} className={names} style={style}>
      {body}
    </Link>
  ) : (
    <div className={names} style={style}>
      {body}
    </div>
  );
}

export function DashboardPage() {
  const { t } = useTranslation();
  const can = useCan();
  const { data, error } = useBarcodeDashboard({ query: { staleTime: 0 } });

  if (!data) return <QueryPending error={error} />;

  return (
    <div className={adminClasses.page}>
      <Group justify="space-between" align="center">
        <h2 className={adminClasses.title}>{t('barcode.dashboard.title')}</h2>
        {can('barcode.report.create') && (
          <Button component={Link} to={BARCODE_ROUTES.add} mih={44}>
            {t('barcode.add.title')}
          </Button>
        )}
      </Group>
      <section aria-label={t('barcode.dashboard.byStatus')} className={classes.cards}>
        <Card
          label={t('barcode.dashboard.myTasks')}
          value={data.my_tasks}
          to={`${BARCODE_ROUTES.reports}?my_tasks=true`}
          className={classes.tasks}
        />
        {DASHBOARD_STATUSES.map((status) => (
          <Card
            key={status}
            label={t(`report.status.${String(status)}`)}
            value={data.by_status[String(status)] ?? 0}
            to={`${BARCODE_ROUTES.reports}?status=${String(status)}`}
            accent={`var(--mantine-color-${STATUS_COLOURS[status]}-filled)`}
          />
        ))}
      </section>
      <section aria-label={t('barcode.dashboard.totals')} className={classes.cards}>
        <Card
          label={t('barcode.dashboard.reports')}
          value={data.reports}
          to={BARCODE_ROUTES.reports}
        />
        <Card
          label={t('barcode.dashboard.customers')}
          value={data.customers}
          to="/master/customers"
        />
        <Card label={t('barcode.dashboard.projects')} value={data.projects} to="/master/projects" />
        <Card label={t('barcode.dashboard.users')} value={data.users} />
      </section>
    </div>
  );
}
