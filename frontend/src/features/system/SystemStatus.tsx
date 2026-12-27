import { Badge, Box } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import { useHealthRetrieve } from '@/api/generated';

// D-023: status is polled every 30 s.
const POLL_INTERVAL_MS = 30_000;

export function SystemStatus() {
  const { t } = useTranslation();
  const { isPending, isError } = useHealthRetrieve({
    // `always`: report the server as unavailable rather than pausing when the browser is offline.
    query: { refetchInterval: POLL_INTERVAL_MS, networkMode: 'always' },
  });

  let status = { color: 'green', label: t('system.online') };
  if (isError) status = { color: 'red', label: t('system.offline') };
  else if (isPending) status = { color: 'gray', label: t('system.checking') };

  return (
    // The live region stays mounted so screen readers announce every change.
    <Box role="status">
      <Badge color={status.color} variant="dot" size="lg" tt="none">
        {status.label}
      </Badge>
    </Box>
  );
}
