// Helpers shared by the master-data screens (P2-T03).
import { useQueryClient, type Query } from '@tanstack/react-query';
import { useCallback } from 'react';

import { useCurrentUser } from '@/features/auth/session';

/** Anyone in either section reads master data (D-091). */
export const MASTER_READERS = ['barcode.access', 'lab.access'] as const;

export const ROUTES = {
  customers: '/master/customers',
  offices: '/master/offices',
  plots: '/master/plots',
  projects: '/master/projects',
} as const;

export function recordPath(kind: keyof typeof ROUTES, id: number): string {
  return `${ROUTES[kind]}/${String(id)}`;
}

/** Whether the signed-in person holds a permission. The server checks again (D-003). */
export function useCan(): (code: string) => boolean {
  const { data: user } = useCurrentUser();
  return useCallback((code: string) => user?.permissions.includes(code) ?? false, [user]);
}

function isMasterQuery(query: Query): boolean {
  const [first] = query.queryKey;
  return typeof first === 'string' && first.startsWith('/api/v1/master/');
}

/**
 * Marks every master-data query out of date. Records link to each other, so one change can
 * show on several screens. `active: false` only marks them, for when the screen is leaving.
 */
export function useRefreshMaster(): (options?: { active?: boolean }) => Promise<void> {
  const client = useQueryClient();
  return useCallback(
    ({ active = true } = {}) =>
      client.invalidateQueries({
        predicate: isMasterQuery,
        refetchType: active ? 'active' : 'none',
      }),
    [client],
  );
}

/** Only the values that differ from the record as loaded: a PATCH changes nothing else. */
export function changedValues<T extends Record<string, unknown>>(
  values: T,
  initial: T,
): Partial<T> {
  return Object.fromEntries(
    Object.entries(values).filter(([name, value]) => initial[name] !== value),
  ) as Partial<T>;
}

/** An optional value the API takes as null when empty. */
export function orNull(value: string): string | null {
  const trimmed = value.trim();
  return trimmed === '' ? null : trimmed;
}

type Values = Record<string, string>;

/** The props of a text input bound to one form value and its server errors. */
export function bindText<T extends Values>(
  values: T,
  setValues: (update: (old: T) => T) => void,
  errors: Record<string, string[]>,
) {
  return (name: keyof T & string, label: string) => ({
    label,
    value: values[name],
    error: errors[name]?.join(' '),
    onChange: (event: { currentTarget: { value: string } }) => {
      const { value } = event.currentTarget;
      setValues((old) => ({ ...old, [name]: value }));
    },
  });
}
