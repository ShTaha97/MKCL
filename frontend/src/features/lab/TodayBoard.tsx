// «لوحة اليوم», the lab section's home (spec §5.3): my alerts, my open tasks, the team's
// tasks for managers, and cards that later phases add (P8: the level-receipt morning card).
// Not polled (D-070): read again after each action and on focus.
import { Badge, Text } from '@mantine/core';
import { IconAlertTriangle, IconChecklist, IconUsersGroup } from '@tabler/icons-react';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

import { useLabToday } from '@/api/generated/lab/lab';
import type { Alert } from '@/api/generated/model';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { formatDateTime } from '@/i18n/format';

import classes from './lab.module.css';
import { TaskList } from './TaskList';
import { TODAY_CARDS } from './todayCards';

function Panel({ title, icon, children }: { title: string; icon: ReactNode; children: ReactNode }) {
  return (
    <section className={adminClasses.sheet} aria-label={title}>
      <div className={adminClasses.section}>
        <h2 className={classes.panelTitle}>
          {icon}
          {title}
        </h2>
      </div>
      {children}
    </section>
  );
}

function AlertRow({ alert }: { alert: Alert }) {
  const { t } = useTranslation();
  return (
    <li className={`${classes.row ?? ''} ${classes.alert ?? ''}`} data-red={alert.red || undefined}>
      <div className={classes.rowText}>
        <Text fw={500}>
          <bdi>{alert.text}</bdi>
        </Text>
        <Text className={classes.meta}>
          {t(`lab.departments.${alert.department}`, { defaultValue: alert.department_label })} ·{' '}
          {t('lab.alerts.since', { date: formatDateTime(new Date(alert.since ?? '')) })}
        </Text>
      </div>
      <Badge
        color={alert.red ? 'clay' : alert.level === 'warn' ? 'sand' : 'gray'}
        variant="light"
        tt="none"
      >
        {t(alert.red ? 'lab.alerts.red' : `lab.alerts.levels.${alert.level}`)}
      </Badge>
    </li>
  );
}

export function TodayBoard() {
  const { t } = useTranslation();
  const { data, error } = useLabToday({ query: { staleTime: 0 } });

  if (!data) return <QueryPending error={error} />;

  const cards = data.cards.map((card, index) => {
    const render = TODAY_CARDS[card.kind];
    return render ? <div key={`${card.kind}-${String(index)}`}>{render(card)}</div> : null;
  });

  return (
    <div className={classes.board}>
      {cards}
      <Panel
        title={t('lab.today.alerts')}
        icon={<IconAlertTriangle size={20} aria-hidden="true" />}
      >
        {data.alerts.length === 0 ? (
          <Text c="dimmed" p="md">
            {t('lab.today.noAlerts')}
          </Text>
        ) : (
          <ul className={classes.list}>
            {data.alerts.map((alert) => (
              <AlertRow key={alert.id} alert={alert} />
            ))}
          </ul>
        )}
      </Panel>
      <Panel title={t('lab.today.myTasks')} icon={<IconChecklist size={20} aria-hidden="true" />}>
        <TaskList tasks={data.my_tasks} empty={t('lab.today.noTasks')} />
      </Panel>
      {data.team_tasks && (
        <Panel
          title={t('lab.today.teamTasks')}
          icon={<IconUsersGroup size={20} aria-hidden="true" />}
        >
          <TaskList tasks={data.team_tasks} showAssignee empty={t('lab.today.noTeamTasks')} />
        </Panel>
      )}
    </div>
  );
}
