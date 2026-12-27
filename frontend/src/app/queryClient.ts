import { MutationCache, QueryCache, QueryClient } from '@tanstack/react-query';

import { getNotificationsUnreadCountQueryKey } from '@/api/generated/notifications/notifications';
import { ApiError } from '@/api/http';
import { handleSessionError } from '@/features/auth/session';

// D-065: the unread badge is refreshed after every action, never polled.
async function refreshUnreadCount(client: QueryClient): Promise<void> {
  const filters = { queryKey: getNotificationsUnreadCountQueryKey() };
  // A count requested before the action finished would be out of date.
  await client.cancelQueries(filters);
  await client.invalidateQueries(filters);
}

export function createQueryClient(): QueryClient {
  const client: QueryClient = new QueryClient({
    queryCache: new QueryCache({
      onError: (error) => {
        handleSessionError(client, error);
      },
    }),
    mutationCache: new MutationCache({
      onError: (error) => {
        handleSessionError(client, error);
      },
      onSettled: () => {
        void refreshUnreadCount(client);
      },
    }),
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        refetchOnWindowFocus: true,
        // Client errors will not succeed on a second try.
        retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 2,
      },
    },
  });
  return client;
}
