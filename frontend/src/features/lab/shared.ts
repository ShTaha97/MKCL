// Helpers shared by the lab's common screens (Phase 5).
import { useQueryClient, type Query } from '@tanstack/react-query';
import { useCallback } from 'react';

export const LAB_ROUTES = {
  tasks: '/lab/tasks',
  inbox: '/lab/inbox',
  settings: '/lab/settings',
} as const;

export const ADMIN_LAB_ROUTES = {
  ai: '/admin/ai',
  trial: '/admin/trial',
} as const;

function isLabQuery(query: Query): boolean {
  const [first] = query.queryKey;
  return typeof first === 'string' && first.startsWith('/api/v1/lab/');
}

/** After an action every lab query is read again. Nothing is polled (D-070). */
export function useRefreshLab(): () => Promise<void> {
  const client = useQueryClient();
  return useCallback(() => client.invalidateQueries({ predicate: isLabQuery }), [client]);
}
