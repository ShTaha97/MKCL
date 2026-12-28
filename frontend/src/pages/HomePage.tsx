import { Paper, Stack } from '@mantine/core';

import { currentSection } from '@/features/auth/section';
import { useCurrentUser } from '@/features/auth/session';
import { DashboardPage } from '@/features/barcode/DashboardPage';
import { SystemStatus } from '@/features/system/SystemStatus';

export function HomePage() {
  const { data: user } = useCurrentUser();
  // The barcode section's home is its dashboard (D-014).
  const barcode = user ? currentSection(user) === 'barcode' : false;

  return (
    <Stack gap="lg">
      {barcode && <DashboardPage />}
      <Paper withBorder p="lg" maw={barcode ? 1100 : undefined}>
        <SystemStatus />
      </Paper>
    </Stack>
  );
}
