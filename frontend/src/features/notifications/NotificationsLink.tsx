import { ActionIcon } from '@mantine/core';
import { IconBell } from '@tabler/icons-react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { useNotificationsUnreadCount } from '@/api/generated/notifications/notifications';
import classes from '@/features/notifications/NotificationsLink.module.css';
import { formatNumber } from '@/i18n/format';

const BADGE_CAP = 99;

export function NotificationsLink() {
  const { t } = useTranslation();
  // D-065: fresh on reload, on return to the tab and after actions; never polled.
  const { data } = useNotificationsUnreadCount({
    query: { staleTime: 0, refetchOnWindowFocus: true },
  });
  const unread = data?.unread ?? 0;
  const label =
    unread > 0
      ? t('notifications.titleUnread', { total: formatNumber(unread) })
      : t('notifications.title');

  return (
    <ActionIcon
      component={Link}
      to="/notifications"
      variant="default"
      size="md"
      className={classes.link}
      aria-label={label}
      title={label}
    >
      <IconBell size={20} stroke={1.8} aria-hidden="true" />
      {unread > 0 && (
        <span className={`num ${classes.badge ?? ''}`} aria-hidden="true">
          {unread > BADGE_CAP ? `${formatNumber(BADGE_CAP)}+` : formatNumber(unread)}
        </span>
      )}
    </ActionIcon>
  );
}
