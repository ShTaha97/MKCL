import { DirectionProvider, MantineProvider, useDirection } from '@mantine/core';
import { QueryClientProvider, type QueryClient } from '@tanstack/react-query';
import { ReactQueryDevtools } from '@tanstack/react-query-devtools';
import { useLayoutEffect, useState, type ReactNode } from 'react';
import { I18nextProvider, useTranslation } from 'react-i18next';

import { createQueryClient } from '@/app/queryClient';
import i18n from '@/i18n';
import { cssVariablesResolver, theme } from '@/theme';

// Keeps Mantine's direction in step with the language.
function DirectionSync() {
  const { i18n: instance } = useTranslation();
  const { setDirection } = useDirection();
  const direction = instance.dir(instance.language);

  useLayoutEffect(() => {
    setDirection(direction);
  }, [direction, setDirection]);

  return null;
}

interface AppProvidersProps {
  children: ReactNode;
  queryClient?: QueryClient;
}

export function AppProviders({ children, queryClient }: AppProvidersProps) {
  const [client] = useState(() => queryClient ?? createQueryClient());

  return (
    <I18nextProvider i18n={i18n}>
      <DirectionProvider initialDirection={i18n.dir(i18n.language)} detectDirection={false}>
        <DirectionSync />
        <MantineProvider
          theme={theme}
          cssVariablesResolver={cssVariablesResolver}
          defaultColorScheme="light"
        >
          <QueryClientProvider client={client}>
            {children}
            {/* Not under browser automation: its button would end up in Playwright screenshots. */}
            {import.meta.env.MODE === 'development' && !navigator.webdriver && (
              <ReactQueryDevtools />
            )}
          </QueryClientProvider>
        </MantineProvider>
      </DirectionProvider>
    </I18nextProvider>
  );
}
