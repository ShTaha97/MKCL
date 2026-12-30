// The audit log, newest first (D-052..D-054, D-071). Nothing here writes.
import { Button, Select, Text } from '@mantine/core';
import { keepPreviousData } from '@tanstack/react-query';
import { useId, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { useAuditEventsList } from '@/api/generated/audit/audit';
import type { AuditEvent } from '@/api/generated/model';
import classes from '@/features/admin/admin.module.css';
import { PageControls } from '@/features/admin/PageControls';
import { QueryPending } from '@/features/admin/QueryPending';
import { formatDateTime } from '@/i18n/format';

const GROUPS = [
  { value: 'all', label: 'audit.groups.all' },
  { value: 'auth.', label: 'audit.groups.auth' },
  { value: 'accounts.', label: 'audit.groups.accounts' },
  { value: 'access.', label: 'audit.groups.access' },
  { value: 'secrets.', label: 'audit.groups.secrets' },
  { value: 'master.', label: 'audit.groups.master' },
] as const;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

/** Field names and values as recorded: data, so each is isolated in its own direction. */
function Values({ title, value }: { title: string; value: unknown }) {
  if (!isRecord(value) || Object.keys(value).length === 0) return null;

  return (
    <div>
      <h3 className={classes.heading}>{title}</h3>
      <dl className={classes.values}>
        {Object.entries(value).map(([name, item]) => (
          <div key={name}>
            <dt dir="ltr">{name}</dt>
            <dd>
              <bdi>{typeof item === 'string' ? item : JSON.stringify(item)}</bdi>
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

function EventRow({ event }: { event: AuditEvent }) {
  const { t, i18n } = useTranslation();
  const [open, setOpen] = useState(false);
  const panel = useId();
  const key = `audit.actions.${event.action}`;

  return (
    <li className={classes.event} data-audit-row>
      <div className={classes.eventLine}>
        <time className={`num ${classes.muted ?? ''}`} dateTime={event.at} dir="ltr">
          {formatDateTime(new Date(event.at))}
        </time>
        <bdi>{event.actor_label || t('audit.system')}</bdi>
        <span className={classes.action}>{i18n.exists(key) ? t(key) : event.action}</span>
        <bdi className={`num ${classes.muted ?? ''}`} dir="ltr">
          {event.target_type && `${event.target_type} #${event.target_id}`}
        </bdi>
        <Button
          variant="subtle"
          mih={44}
          aria-expanded={open}
          aria-controls={open ? panel : undefined}
          onClick={() => setOpen(!open)}
        >
          {t('audit.details')}
        </Button>
      </div>
      {open && (
        <div id={panel} className={classes.details}>
          <Values title={t('audit.before')} value={event.before} />
          <Values title={t('audit.after')} value={event.after} />
          <Values title={t('audit.meta')} value={event.meta} />
          <Text size="sm" c="dimmed">
            {t('audit.ip')}: <bdi dir="ltr">{event.ip ?? '—'}</bdi>
          </Text>
        </div>
      )}
    </li>
  );
}

export function AuditPage() {
  const { t } = useTranslation();
  const [group, setGroup] = useState('all');
  const [page, setPage] = useState(1);
  const { data, error, isPlaceholderData } = useAuditEventsList(
    { ...(group !== 'all' && { action: group }), ...(page > 1 && { page }) },
    { query: { placeholderData: keepPreviousData, staleTime: 0 } },
  );

  return (
    <div className={classes.page}>
      <div className={classes.toolbar}>
        <Select
          label={t('audit.type')}
          data={GROUPS.map(({ value, label }) => ({ value, label: t(label) }))}
          value={group}
          allowDeselect={false}
          // The box never scrolls away from its list; detection only hides it in tests.
          comboboxProps={{ hideDetached: false }}
          className={classes.search}
          onChange={(value) => {
            setGroup(value ?? 'all');
            setPage(1);
          }}
        />
      </div>
      {error && data && <QueryPending error={error} />}
      {!data ? (
        <QueryPending error={error} />
      ) : (
        <>
          <div className={classes.sheet}>
            {data.results.length === 0 ? (
              <Text c="dimmed" p="lg">
                {t('audit.empty')}
              </Text>
            ) : (
              <ul className={classes.events}>
                {data.results.map((event) => (
                  <EventRow key={event.id} event={event} />
                ))}
              </ul>
            )}
          </div>
          <PageControls
            page={page}
            count={data.count}
            hasPrevious={!isPlaceholderData && Boolean(data.previous)}
            hasNext={!isPlaceholderData && Boolean(data.next)}
            onChange={setPage}
          />
        </>
      )}
    </div>
  );
}
