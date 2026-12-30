// The project's stage events (append-only) and its log «سجل المشروع».
import { Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import type { SoilProjectDetail } from '@/api/generated/model';
import adminClasses from '@/features/admin/admin.module.css';
import { formatDateTime } from '@/i18n/format';

import classes from '../soil.module.css';

function when(at: string | undefined): string {
  return at ? formatDateTime(new Date(at)) : '';
}

export function HistoryPanel({ project }: { project: SoilProjectDetail }) {
  const { t } = useTranslation();
  const events = [...project.events].reverse();
  const lines = [...project.log_lines].reverse();

  return (
    <div className={classes.history}>
      <section className={adminClasses.section} aria-labelledby="soil-log-lines">
        <h3 id="soil-log-lines" className={adminClasses.heading}>
          {t('soil.project.logLines')}
        </h3>
        {lines.length === 0 ? (
          <Text c="dimmed">{t('soil.project.noLogLines')}</Text>
        ) : (
          <ul className={classes.lines}>
            {lines.map((line, index) => (
              <li
                key={`${line.at ?? ''}-${String(index)}`}
                className={classes.line}
                data-level={line.level}
              >
                <bdi>{line.text}</bdi>
                <span className={classes.when}>
                  <bdi dir="ltr">{when(line.at)}</bdi>
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
      <section className={adminClasses.section} aria-labelledby="soil-events">
        <h3 id="soil-events" className={adminClasses.heading}>
          {t('soil.project.events')}
        </h3>
        <ul className={classes.lines}>
          {events.map((event, index) => (
            <li key={`${event.at ?? ''}-${String(index)}`} className={classes.line}>
              <span>
                <strong>{t(`soil.actions.${event.action}`, { defaultValue: event.action })}</strong>
                {' — '}
                {event.from_stage ? `${String(event.from_stage)} ← ` : ''}
                {String(event.to_stage)}
                {event.actor_name && (
                  <>
                    {' · '}
                    <bdi>{event.actor_name}</bdi>
                  </>
                )}
              </span>
              {event.note && (
                <span className={classes.note}>
                  <bdi>{event.note}</bdi>
                </span>
              )}
              <span className={classes.when}>
                <bdi dir="ltr">{when(event.at)}</bdi>
              </span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
