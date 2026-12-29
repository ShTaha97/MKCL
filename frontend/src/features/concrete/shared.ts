// Helpers shared by the concrete screens «الخرسانة» (Phase 11, D-146, D-147).
import { useQueryClient, type Query } from '@tanstack/react-query';
import { useCallback } from 'react';

import { uploadFile } from '@/lib/upload';

export const CONCRETE_ROUTES = {
  list: '/concrete',
  new: '/concrete/new',
  board: '/concrete/tank',
} as const;

/** The permission codes of the concrete stages (docs/permissions.md). */
export const MANAGE = 'lab.concrete.manage';
export const POUR = 'lab.concrete.pour';
export const RECEIVE = 'lab.concrete.receive';
export const CODE = 'lab.concrete.code';
export const STORE = 'lab.concrete.store';
export const CRUSH = 'lab.concrete.crush';
export const FINAL = 'lab.final_approve';
export const READERS = [MANAGE, POUR, RECEIVE, CODE, STORE, CRUSH, FINAL] as const;

export const STATES = [
  'new',
  'distributed',
  'executed',
  'assigned',
  'delivered',
  'nc',
  'coded',
  'tank',
  'issued',
] as const;

/** The batch fields (old POUR_LOADF), in the order of the old form. */
export const LOAD_FIELDS = [
  'mixer',
  'ticket',
  'qty',
  'dispatch',
  'arrival',
  'start',
  'end',
  'ambient_temp',
  'concrete_temp',
  'slump',
  'air',
  'unit_weight',
  'cylinders',
] as const;
export type LoadField = (typeof LOAD_FIELDS)[number];
export type LoadRow = Record<LoadField, string>;

export const CRUSH_PHOTOS = ['machine', 'weight', 'size'] as const;
export type CrushPhoto = (typeof CRUSH_PHOTOS)[number];
export const FRACTURES = [1, 2, 3, 4, 5, 6] as const;

export function pourPath(id: number): string {
  return `${CONCRETE_ROUTES.list}/${String(id)}`;
}

export function crushPath(id: number, age: number): string {
  return `${pourPath(id)}/ages/${String(age)}/crush`;
}

export function reportPath(id: number, age: number): string {
  return `${pourPath(id)}/ages/${String(age)}/report`;
}

export function emptyLoad(): LoadRow {
  return Object.fromEntries(LOAD_FIELDS.map((name) => [name, ''])) as LoadRow;
}

/** Uploads the chosen photos and returns their stored-file ids. */
export async function uploadPhotos(files: readonly File[]): Promise<string[]> {
  const ids: string[] = [];
  for (const file of files) ids.push(await uploadFile(file, { kind: 'image' }));
  return ids;
}

function isConcreteQuery(query: Query): boolean {
  const [first] = query.queryKey;
  return (
    typeof first === 'string' &&
    (first.startsWith('/api/v1/concrete/') || first.startsWith('/api/v1/lab/today/'))
  );
}

/** After an action the concrete screens read again; nothing is polled (D-070). */
export function useRefreshConcrete(): () => Promise<void> {
  const client = useQueryClient();
  return useCallback(() => client.invalidateQueries({ predicate: isConcreteQuery }), [client]);
}

export function holdsAny(permissions: readonly string[] | undefined, codes: readonly string[]) {
  return codes.some((code) => permissions?.includes(code) ?? false);
}
