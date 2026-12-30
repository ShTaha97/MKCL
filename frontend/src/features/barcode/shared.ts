// Helpers shared by the barcode screens (P3-T07).
import { useQueryClient, type Query } from '@tanstack/react-query';
import { useCallback, useEffect, useRef, useState } from 'react';

import {
  getBarcodeReportsRetrieveQueryKey,
  useBarcodeJobsList,
} from '@/api/generated/barcode/barcode';
import type { BulkJob, Report } from '@/api/generated/model';
import type { ReportStatus } from '@/shared/ReportStatusBadge';

export const BARCODE_ROUTES = {
  reports: '/barcode/reports',
  add: '/barcode/reports/new',
  types: '/barcode/types',
} as const;

export function reportPath(id: number | string): string {
  return `${BARCODE_ROUTES.reports}/${String(id)}`;
}

/** Every status in the order of the workflow; 6 (deleted) only for those who see it. */
export const STATUSES: readonly ReportStatus[] = [1, 3, 7, 5, 4, 0, 2, 6];

/** The workflow statuses the dashboard shows as cards (D-014). */
export const DASHBOARD_STATUSES: readonly ReportStatus[] = [1, 3, 4, 7, 5];

function isBarcodeQuery(query: Query): boolean {
  const [first] = query.queryKey;
  return typeof first === 'string' && first.startsWith('/api/v1/barcode/');
}

/**
 * After an action: the report as the server answered it goes straight into the cache,
 * and every other barcode query (list, dashboard, history, versions) is marked out of date.
 * Nothing is polled (D-070); this is how counts and lists stay current.
 */
export function useRefreshBarcode(): (report?: Report) => Promise<void> {
  const client = useQueryClient();
  return useCallback(
    async (report?: Report) => {
      if (report) client.setQueryData(getBarcodeReportsRetrieveQueryKey(report.id), report);
      const own = report ? getBarcodeReportsRetrieveQueryKey(report.id)[0] : undefined;
      await client.invalidateQueries({
        predicate: (query) => isBarcodeQuery(query) && query.queryKey[0] !== own,
      });
    },
    [client],
  );
}

/** The download address of a report's PDF; streamed by Django (D-059). */
export function downloadUrl(
  id: number,
  copy: 'original' | 'stamped',
  { version, inline = false }: { version?: number; inline?: boolean } = {},
): string {
  const query = new URLSearchParams({ copy });
  if (version !== undefined) query.set('version', String(version));
  if (inline) query.set('inline', 'true');
  return `/api/v1/barcode/reports/${String(id)}/download/?${query.toString()}`;
}

/** How often a running bulk job of one's own is read again (D-116). */
export const JOB_POLL_MS = 3000;
const JOB_KEY = 'mkcl.bulkJob';
const CLOSED_JOB_KEY = 'mkcl.bulkJobClosed';
/** A job that ended this recently is still shown to a person coming back (D-153). */
const RECENT_JOB_MS = 60 * 60_000;

// localStorage can be unavailable (private browsing, blocked storage).
function closedJob(): number | null {
  try {
    const stored = localStorage.getItem(CLOSED_JOB_KEY);
    return stored ? Number(stored) : null;
  } catch {
    return null;
  }
}

/** Remembered so that a job the person closed is not brought back. */
export function rememberClosedJob(id: number): void {
  try {
    localStorage.setItem(CLOSED_JOB_KEY, String(id));
  } catch {
    // Without storage the job may show again; nothing else depends on it.
  }
}

function worthShowing(job: BulkJob): boolean {
  if (job.id === closedJob()) return false;
  if (job.state !== 'done') return true;
  return job.finished_at !== null && Date.now() - Date.parse(job.finished_at) <= RECENT_JOB_MS;
}

/**
 * Brings back this person's job after they left the page (D-153): their newest one, if it
 * still runs or ended within the hour. Looked up once per visit, and only when the browser
 * session holds no job. `allowed`: they may bulk-approve.
 */
export function useRecoverBulkJob(
  allowed: boolean,
  jobId: number | null,
  setJobId: (id: number) => void,
): void {
  const [look] = useState(() => jobId === null);
  const looked = useRef(false);
  const { data, isFetchedAfterMount } = useBarcodeJobsList(undefined, {
    query: { enabled: allowed && look, staleTime: 0 },
  });

  useEffect(() => {
    // A cached list may be from before a job was started or closed: wait for a fresh one.
    if (looked.current || !data || !isFetchedAfterMount) return;
    looked.current = true;
    const [newest] = data.results;
    if (jobId === null && newest && worthShowing(newest)) setJobId(newest.id);
  }, [data, isFetchedAfterMount, jobId, setJobId]);
}

/** The bulk job this person last started, kept for the browser session. */
export function useBulkJob(): [number | null, (id: number | null) => void] {
  const [id, setId] = useState<number | null>(() => {
    const stored = sessionStorage.getItem(JOB_KEY);
    return stored ? Number(stored) : null;
  });
  const set = (next: number | null) => {
    if (next === null) sessionStorage.removeItem(JOB_KEY);
    else sessionStorage.setItem(JOB_KEY, String(next));
    setId(next);
  };
  return [id, set];
}
