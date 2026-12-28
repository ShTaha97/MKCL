import { Paper, Stack } from '@mantine/core';

import { currentSection } from '@/features/auth/section';
import { useCurrentUser } from '@/features/auth/session';
import { DashboardPage } from '@/features/barcode/DashboardPage';
import { TodayBoard } from '@/features/lab/TodayBoard';
import { SystemStatus } from '@/features/system/SystemStatus';

export function HomePage() {
  const { data: user } = useCurrentUser();
  const section = user ? currentSection(user) : null;
  // The barcode section's home is its dashboard (D-014); the lab's is «لوحة اليوم» (§5.3).
  const board = section === 'barcode' || section === 'lab';

  return (
    <Stack gap="lg">
      {section === 'barcode' && <DashboardPage />}
      {section === 'lab' && <TodayBoard />}
      <Paper withBorder p="lg" maw={board ? 1100 : undefined}>
        <SystemStatus />
      </Paper>
    </Stack>
  );
}
