// Helpers shared by the soil screens (Phase 6: intake → field).
import { useQueryClient, type Query } from '@tanstack/react-query';
import { useCallback } from 'react';

import type { SoilRig } from '@/api/generated/model';
import { formatDate } from '@/i18n/format';

export const SOIL_ROUTES = {
  projects: '/soil/projects',
  dispatch: '/soil/dispatch',
  rigs: '/soil/rigs',
  route: '/soil/field',
  logs: '/soil/field/logs',
} as const;

export function projectPath(id: number): string {
  return `${SOIL_ROUTES.projects}/${String(id)}`;
}

export function logPath(id: number): string {
  return `${SOIL_ROUTES.logs}/${String(id)}`;
}

/** The 10 stages (D-127); their names are `soil.stages.<n>`. */
export const STAGES = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10] as const;

/** The board's rows. The schema leaves them untyped (method fields), so they are named here. */
export interface BoardStop {
  id: number;
  lane: number | null;
  position: number;
  soil_project: number | null;
  mg: string;
  code: string;
  client: string;
  district: string;
  priority: 'normal' | 'urgent';
  note: string;
  time: string;
  tag: string;
  engineer: number | null;
  engineer_name: string;
  engineer_check: string;
  merged_with_previous: boolean;
  total_boreholes: number | null;
  total_cores: number | null;
  wait_reason: string;
  state: 'planned' | 'arrived' | 'problem' | 'done';
  problem: string;
  /** Null: nothing to approve (a temporary stop, or no plot yet). */
  plot_approved: boolean | null;
}

export interface BoardLane {
  id: number;
  rig: SoilRig;
  is_off: boolean;
  stops: BoardStop[];
}

export interface BoardChange {
  text: string;
  actor_name: string;
  at: string;
}

export interface UnpaidProject {
  id: number;
  mg: string;
  customer_name: string;
}

export interface StageMove {
  to: number;
  action: string;
  needs_note: boolean;
}

export interface StageStamp {
  stage: number;
  by: string;
  at: string;
}

/** One thing the driller must still fill before the log can be sent. */
export interface MissingItem {
  code: string;
  text: string;
  borehole: string;
}

export function rows<T>(list: readonly unknown[] | undefined): T[] {
  return (list ?? []) as T[];
}

/** Tomorrow on the viewer's calendar, as YYYY-MM-DD: the board's default day. */
export function tomorrow(now = new Date()): string {
  const next = new Date(now);
  next.setDate(next.getDate() + 1);
  return formatDate(next);
}

export function today(now = new Date()): string {
  return formatDate(now);
}

function isSoilQuery(query: Query): boolean {
  const [first] = query.queryKey;
  return typeof first === 'string' && first.startsWith('/api/v1/soil/');
}

/** After an action the soil screens read again; nothing is polled (D-070). */
export function useRefreshSoil(): () => Promise<void> {
  const client = useQueryClient();
  return useCallback(() => client.invalidateQueries({ predicate: isSoilQuery }), [client]);
}

/** A number typed in either digit set, or null when empty or not a number. */
export function toNumber(text: string): number | null {
  const latin = text
    .trim()
    .replace(/[٠-٩]/g, (digit) => String(digit.charCodeAt(0) - 0x660))
    .replace(/[۰-۹]/g, (digit) => String(digit.charCodeAt(0) - 0x6f0))
    .replace('٫', '.');
  if (latin === '') return null;
  const value = Number(latin);
  return Number.isFinite(value) ? value : null;
}
