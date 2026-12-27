import { Container, Group, Stack, Title } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import { SystemStatus } from '@/features/system/SystemStatus';
import { LanguageToggle } from '@/shared/LanguageToggle';

export function HomePage() {
  const { t } = useTranslation();

  return (
    <Container component="main" py="xl">
      <Stack align="flex-start">
        <Group justify="space-between" w="100%">
          <Title order={1}>{t('app.name')}</Title>
          <LanguageToggle />
        </Group>
        <SystemStatus />
      </Stack>
    </Container>
  );
}
