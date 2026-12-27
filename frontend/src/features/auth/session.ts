// Who is signed in, kept in one query: the user, or `null` when signed out.
import { useQuery, type QueryClient } from '@tanstack/react-query';

import { authMe, getAuthMeQueryKey } from '@/api/generated/auth/auth';
import type { CurrentUser } from '@/api/generated/model';
import { clearSection } from '@/features/auth/section';
import { errorCode } from '@/i18n/errors';

// Widened on purpose: the generated key's type would not allow storing `null`.
const ME_KEY: readonly string[] = getAuthMeQueryKey();

async function fetchCurrentUser(signal: AbortSignal): Promise<CurrentUser | null> {
  try {
    const user = await authMe({ signal });
    // A visitor gets 204 No Content, which has no body (D-079).
    return typeof user === 'object' ? user : null;
  } catch (error) {
    if (errorCode(error) === 'not_authenticated') return null;
    throw error;
  }
}

export function useCurrentUser() {
  return useQuery({
    queryKey: ME_KEY,
    queryFn: ({ signal }) => fetchCurrentUser(signal),
  });
}

/** Drops everything cached for the previous user. */
function removeUserData(client: QueryClient): void {
  client.removeQueries({ predicate: (query) => query.queryKey[0] !== ME_KEY[0] });
}

export function startSession(client: QueryClient, user: CurrentUser): void {
  removeUserData(client);
  client.setQueryData<CurrentUser | null>(ME_KEY, user);
}

export function updateCurrentUser(client: QueryClient, user: CurrentUser): void {
  client.setQueryData<CurrentUser | null>(ME_KEY, user);
}

export function endSession(client: QueryClient): void {
  clearSection();
  void client.cancelQueries({ queryKey: ME_KEY });
  client.getMutationCache().clear();
  removeUserData(client);
  client.setQueryData<CurrentUser | null>(ME_KEY, null);
}

/** Reacts to any request that shows the session has changed under us. */
export function handleSessionError(client: QueryClient, error: unknown): void {
  const user = client.getQueryData<CurrentUser | null>(ME_KEY);
  if (!user) return;
  const code = errorCode(error);
  if (code === 'not_authenticated') endSession(client);
  if (code === 'password_change_required') {
    updateCurrentUser(client, { ...user, must_change_password: true });
  }
}
