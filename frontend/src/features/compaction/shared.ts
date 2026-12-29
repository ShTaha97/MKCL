// Helpers shared by the compaction screens «الدمك» (Phase 10, D-146, D-147).
import { useQueryClient, type Query } from '@tanstack/react-query';
import { useCallback } from 'react';

import { toNumber } from '@/features/receipts/shared';

export const COMPACTION_ROUTES = {
  list: '/compaction',
  new: '/compaction/new',
  mine: '/compaction/mine',
  final: '/compaction/final',
  contracts: '/compaction/contracts',
  newContract: '/compaction/contracts/new',
} as const;

export const MANAGE = 'lab.compaction.manage';
export const FINAL = 'lab.final_approve';
export const MONEY = 'lab.money.view';
export const READERS = [MANAGE, FINAL] as const;

export const TEMPLATES = ['general', 'company', 'plan'] as const;
export const REQUIRED = [95, 98, 100, 90] as const;
export const MATERIALS = ['Rocks', 'Backfill', 'Base', 'Subbase', 'Subgrade'] as const;
export const PAY = ['unpaid', 'paid', 'contract'] as const;
export const MAX_PHOTOS = 3;

export function requestPath(id: number): string {
  return `${COMPACTION_ROUTES.list}/${String(id)}`;
}

export function entryPath(id: number): string {
  return `${requestPath(id)}/entry`;
}

export function reportPath(id: number): string {
  return `${requestPath(id)}/report`;
}

export function contractPath(id: number): string {
  return `${COMPACTION_ROUTES.contracts}/${String(id)}`;
}

export function photoUrl(requestId: number, photoId: number): string {
  return `/api/v1/compaction/${String(requestId)}/photos/${String(photoId)}/image/`;
}

export interface LivePoint {
  dry: number | null;
  pct: number | null;
  passed: boolean | null;
}

/** dmkDry / dmkPct / dmkPass as the technician types; the server judges again (D-147 #3). */
export function livePoint(wet: string, wc: string, mdd: string, required: number): LivePoint {
  const wetValue = toNumber(wet);
  const wcValue = toNumber(wc);
  const mddValue = toNumber(mdd);
  if (wetValue === null || wcValue === null || 1 + wcValue / 100 <= 0) {
    return { dry: null, pct: null, passed: null };
  }
  const dry = wetValue / (1 + wcValue / 100);
  if (mddValue === null || mddValue === 0) return { dry, pct: null, passed: null };
  const pct = (dry / mddValue) * 100;
  // PASS on the printed 1-decimal value.
  return { dry, pct, passed: Math.round(pct * 10) / 10 >= required };
}

function isCompactionQuery(query: Query): boolean {
  const [first] = query.queryKey;
  return (
    typeof first === 'string' &&
    (first.startsWith('/api/v1/compaction/') || first.startsWith('/api/v1/lab/'))
  );
}

/** After an action the compaction screens read again; nothing is polled (D-070). */
export function useRefreshCompaction(): () => Promise<void> {
  const client = useQueryClient();
  return useCallback(() => client.invalidateQueries({ predicate: isCompactionQuery }), [client]);
}
