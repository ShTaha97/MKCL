// The signed-in user's notifications, newest first (D-063..D-065).
import { Alert, Loader, Text, VisuallyHidden } from '@mantine/core';
import { useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';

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

function NotificationItem({ item }: { item: Notification }) {
  const { t } = useTranslation();
  const { text } = item.params;
  const known = item.kind === 'system.notice' && typeof text === 'string';
  const created = item.created_at ? new Date(item.created_at) : undefined;

  return (
    <li className={classes.item} data-unread={!item.read || undefined}>
      <Text className={classes.text}>
        {!item.read && <VisuallyHidden>{t('notifications.unread')}: </VisuallyHidden>}
        {/* Isolated: its direction is its own, not that of the hidden label. */}
        <bdi>{known ? text : t('notifications.generic')}</bdi>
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
