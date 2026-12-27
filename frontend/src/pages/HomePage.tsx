import { Paper } from '@mantine/core';

import { SystemStatus } from '@/features/system/SystemStatus';

export function HomePage() {
  return (
    <Paper withBorder p="lg">
      <SystemStatus />
    </Paper>
  );
}
