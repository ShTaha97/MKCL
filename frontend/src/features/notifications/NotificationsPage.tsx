// The signed-in user's notifications, newest first (D-063..D-065).
import { Alert, Loader, Text, VisuallyHidden } from '@mantine/core';
import { useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import type { Notification } from '@/api/generated/model';
import {
  useNotificationsList,
  useNotificationsReadAll,
} from '@/api/generated/notifications/notifications';
import classes from '@/features/notifications/NotificationsPage.module.css';
import { errorMessage } from '@/i18n/errors';
import { formatDateTime } from '@/i18n/format';

/** Marks what the screen showed as read, once for each newest id. */
function useMarkShownAsRead(items: Notification[] | undefined) {
  const { mutate } = useNotificationsReadAll();
  const posted = useRef(0);

  useEffect(() => {
    if (!items?.some((item) => !item.read)) return;
    const newest = Math.max(...items.map((item) => item.id));
    if (newest === posted.current) return;
    posted.current = newest;
    mutate({ data: { up_to: newest } });
  }, [items, mutate]);
}

/** Kinds with their own text, filled from the notification's params. */
const KNOWN_KINDS = new Set([
  'barcode.report.new_for_you',
  'barcode.report.responsible_assigned',
  'barcode.report.approver_assigned',
  'barcode.report.needs_review',
  'barcode.report.awaiting_final',
  'barcode.report.rejected',
  'barcode.report.approved_yours',
  'barcode.report.approved',
  'barcode.report.note_added',
  'barcode.bulk.finished',
]);

/** Where a notification leads: the report it is about. */
function targetPath(item: Notification): string | null {
  return item.target_type === 'barcode.report' && item.target_id
    ? `/barcode/reports/${item.target_id}`
    : null;
}

function NotificationItem({ item }: { item: Notification }) {
  const { t } = useTranslation();
  const { text } = item.params;
  const created = item.created_at ? new Date(item.created_at) : undefined;
  let shown: string;
  if (item.kind === 'system.notice' && typeof text === 'string') shown = text;
  else if (KNOWN_KINDS.has(item.kind)) shown = t(`notifications.kinds.${item.kind}`, item.params);
  else shown = t('notifications.generic');
  const path = targetPath(item);

  return (
    <li className={classes.item} data-unread={!item.read || undefined}>
      <Text className={classes.text}>
        {!item.read && <VisuallyHidden>{t('notifications.unread')}: </VisuallyHidden>}
        {/* Isolated: its direction is its own, not that of the hidden label. */}
        {path ? (
          <Link to={path} className={classes.link}>
            <bdi>{shown}</bdi>
          </Link>
        ) : (
          <bdi>{shown}</bdi>
        )}
      </Text>
      {created && (
        <time className={`num ${classes.date ?? ''}`} dateTime={item.created_at} dir="ltr">
          {formatDateTime(created)}
        </time>
      )}
    </li>
  );
}

export function NotificationsPage() {
  const { t } = useTranslation();
  const { data, error } = useNotificationsList({ query: { staleTime: 0 } });
  useMarkShownAsRead(data);

  if (!data) {
    return error ? (
      <Alert color="clay" variant="light">
        {errorMessage(error)}
      </Alert>
    ) : (
      <Loader size="sm" aria-label={t('common.loading')} />
    );
  }

  return (
    <div className={classes.sheet}>
      {data.length === 0 ? (
        <Text c="dimmed" p="lg">
          {t('notifications.empty')}
        </Text>
      ) : (
        <ul className={classes.list}>
          {data.map((item) => (
            <NotificationItem key={item.id} item={item} />
          ))}
        </ul>
      )}
    </div>
  );
}
