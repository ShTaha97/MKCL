// Helpers shared by the lab sample screens «العينات» (Phase 9, D-147).
import { useQueryClient, type Query } from '@tanstack/react-query';
import { useCallback } from 'react';

export const SAMPLE_ROUTES = {
  list: '/samples',
  new: '/samples/new',
} as const;

/** The permission codes of the samples screens (D-147 #1). */
export const MANAGE = 'lab.samples.manage';
export const APPROVE = 'lab.samples.approve';
export const MONEY = 'lab.money.view';
export const READERS = [MANAGE, APPROVE] as const;

export const SAMPLE_TYPES = ['soil', 'abc', 'sand', 'aggregate'] as const;
export type SampleTypeKey = (typeof SAMPLE_TYPES)[number];
export const STATES = ['new', 'in_lab', 'testing', 'checking', 'issued'] as const;
export const TABS = ['all', 'inbox', 'mine'] as const;
export type Tab = (typeof TABS)[number];
export const PAY = ['unpaid', 'paid', 'contract'] as const;

export function samplePath(id: number): string {
  return `${SAMPLE_ROUTES.list}/${String(id)}`;
}

export function newSamplePath(type: string): string {
  return `${SAMPLE_ROUTES.new}?type=${encodeURIComponent(type)}`;
}

export function photoUrl(sampleId: number, photoId: number): string {
  return `/api/v1/samples/${String(sampleId)}/photos/${String(photoId)}/image/`;
}

export function resultUrl(sampleId: number, testId: number): string {
  return `/api/v1/samples/${String(sampleId)}/tests/${String(testId)}/result/`;
}

/** Photos needed at receipt: 1 when the client brought it, 2 when the technician did. */
export function minPhotos(mode: string): number {
  return mode === 'tech' ? 2 : 1;
}

export function isSampleType(value: string | null): value is SampleTypeKey {
  return (SAMPLE_TYPES as readonly string[]).includes(value ?? '');
}

function isSampleQuery(query: Query): boolean {
  const [first] = query.queryKey;
  return typeof first === 'string' && first.startsWith('/api/v1/samples/');
}

/** Marks every samples query out of date after a change. */
export function useRefreshSamples(): () => Promise<void> {
  const client = useQueryClient();
  return useCallback(() => client.invalidateQueries({ predicate: isSampleQuery }), [client]);
}
