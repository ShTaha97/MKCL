// The resend queue for field submissions (D-022, D-125).
// A submission is stored on the device first, with a client-generated UUID sent as the
// `Idempotency-Key` header; the server creates at most one record per UUID, so resending
// after a lost answer is safe. The queue is sent again when the connection returns.
import { del, entries, set } from 'idb-keyval';

import { ApiError, apiFetch } from '@/api/http';

import { deleteDraft, store } from './draftStore';

export interface QueuedSubmission {
  /** Also the Idempotency-Key. */
  id: string;
  url: string;
  method: 'POST' | 'PUT' | 'PATCH';
  body: unknown;
  /** A draft to delete once the server accepts the submission. */
  draftKey?: string;
  createdAt: number;
  attempts: number;
  /** Set when the server refused it: it is kept for the person to see, not resent. */
  error?: { status: number; body: unknown };
}

export type Sender = (item: QueuedSubmission) => Promise<unknown>;

export const IDEMPOTENCY_HEADER = 'Idempotency-Key';

export const sendWithKey: Sender = (item) =>
  apiFetch(item.url, {
    method: item.method,
    body: JSON.stringify(item.body),
    headers: { [IDEMPOTENCY_HEADER]: item.id },
  });

type Listener = () => void;
const listeners = new Set<Listener>();
let sending = false;

export function subscribe(listener: Listener): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function changed(): void {
  for (const listener of listeners) listener();
}

export function isSending(): boolean {
  return sending;
}

export async function queued(): Promise<QueuedSubmission[]> {
  const all = await entries<string, QueuedSubmission>(store('queue'));
  return all.map(([, item]) => item).sort((a, b) => a.createdAt - b.createdAt);
}

let lastStamp = 0;

/** Strictly increasing, so two submissions in the same millisecond keep their order. */
function nextStamp(): number {
  lastStamp = Math.max(Date.now(), lastStamp + 1);
  return lastStamp;
}

export async function enqueue(
  submission: Pick<QueuedSubmission, 'url' | 'method' | 'body' | 'draftKey'>,
): Promise<QueuedSubmission> {
  const item: QueuedSubmission = {
    ...submission,
    id: crypto.randomUUID(),
    createdAt: nextStamp(),
    attempts: 0,
  };
  await set(item.id, item, store('queue'));
  changed();
  return item;
}

export async function discard(id: string): Promise<void> {
  await del(id, store('queue'));
  changed();
}

/** Worth trying again later: no answer, a server fault, or "too many requests". */
function retryable(error: unknown): boolean {
  if (!(error instanceof ApiError)) return true;
  return error.status >= 500 || error.status === 408 || error.status === 429;
}

export interface FlushResult {
  sent: number;
  failed: number;
  remaining: number;
}

/**
 * Sends the waiting submissions oldest first. Stops at the first one that may succeed
 * later (offline, server fault), so the order is kept. A refused one is marked and skipped.
 */
export async function flush(send: Sender = sendWithKey): Promise<FlushResult> {
  const result: FlushResult = { sent: 0, failed: 0, remaining: 0 };
  if (sending) return { ...result, remaining: (await queued()).length };
  sending = true;
  changed();
  try {
    for (const item of await queued()) {
      if (item.error) continue;
      try {
        await send(item);
      } catch (error) {
        const next = { ...item, attempts: item.attempts + 1 };
        if (retryable(error)) {
          await set(item.id, next, store('queue'));
          break;
        }
        const apiError = error as ApiError;
        await set(
          item.id,
          { ...next, error: { status: apiError.status, body: apiError.body } },
          store('queue'),
        );
        result.failed += 1;
        continue;
      }
      await del(item.id, store('queue'));
      if (item.draftKey) await deleteDraft(item.draftKey);
      result.sent += 1;
    }
  } finally {
    sending = false;
    result.remaining = (await queued()).filter((item) => !item.error).length;
    changed();
  }
  return result;
}

/** Sends now, and again whenever the browser comes back online. Returns the cleanup. */
export function startAutoResend(send: Sender = sendWithKey): () => void {
  const run = () => {
    void flush(send);
  };
  window.addEventListener('online', run);
  if (navigator.onLine) run();
  return () => window.removeEventListener('online', run);
}
