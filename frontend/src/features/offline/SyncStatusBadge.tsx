// The saved / sending / offline indicator for field screens (D-022, D-125).
import { Badge } from '@mantine/core';
import {
  IconAlertTriangle,
  IconCircleCheck,
  IconClockHour4,
  IconLoader2,
  IconWifiOff,
  type Icon,
} from '@tabler/icons-react';
import { useTranslation } from 'react-i18next';

import { useSyncStatus, type SyncState } from './useSyncStatus';

const LOOK: Record<SyncState, { color: string; icon: Icon }> = {
  saved: { color: 'green', icon: IconCircleCheck },
  sending: { color: 'oxford', icon: IconLoader2 },
  waiting: { color: 'sand', icon: IconClockHour4 },
  offline: { color: 'gray', icon: IconWifiOff },
  refused: { color: 'clay', icon: IconAlertTriangle },
};

export function SyncStatusBadge() {
  const { t } = useTranslation();
  const { state, pending } = useSyncStatus();
  const { color, icon: StateIcon } = LOOK[state];

  return (
    <Badge
      role="status"
      aria-live="polite"
      color={color}
      variant="light"
      tt="none"
      size="lg"
      leftSection={<StateIcon size={16} aria-hidden="true" />}
    >
      {t(`offline.${state}`, { count: pending })}
    </Badge>
  );
}
