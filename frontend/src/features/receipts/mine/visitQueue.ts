// The technician's submissions through the resend queue (D-022, D-125), as for the driller:
// a photo is kept on the device as a blob and uploaded (chunked) only when it is sent, then
// attached to its slot; the visit itself is sent last. Every submission carries its own
// Idempotency-Key, so a resend after a lost answer never makes a second record.
import { useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useRef, useState } from 'react';

import type { ReceiptDetail, ReceiptPhotoSlotEnum } from '@/api/generated/model';
import { useReceiptsMine } from '@/api/generated/receipts/receipts';
import { ApiError, apiFetch } from '@/api/http';
import { loadDraft, loadPhotos, saveDraft, savePhoto } from '@/features/offline/draftStore';
import {
  enqueue,
  flush,
  IDEMPOTENCY_HEADER,
  isSending,
  queued,
  sendWithKey,
  startAutoResend,
  subscribe,
  type QueuedSubmission,
  type Sender,
} from '@/features/offline/resendQueue';
import { uploadFile } from '@/lib/upload';

const API = '/api/v1/receipts';

export interface PhotoBody {
  slot: ReceiptPhotoSlotEnum;
  /** The draft key the blob is kept under. */
  photoDraft: string;
}

function isPhoto(body: unknown): body is { photoDraft: string } & Record<string, unknown> {
  return typeof body === 'object' && body !== null && 'photoDraft' in body;
}

async function photoFile(draftKey: string): Promise<File> {
  const { file } = await loadPhotos(draftKey);
  // The blob is gone (storage cleared): the server cannot be given this photo.
  if (!file) throw new ApiError(400, { code: 'file_not_usable' });
  return file instanceof File
    ? file
    : new File([file], 'photo.jpg', { type: file.type || 'image/jpeg' });
}

/**
 * Sends one queued item. A photo is uploaded first and sent with every other field of its
 * body, so the driller's borehole photos in the same queue keep their borehole too.
 */
export const visitSender: Sender = async (item) => {
  if (!isPhoto(item.body)) return sendWithKey(item);
  const { photoDraft, ...rest } = item.body;
  const id = await uploadFile(await photoFile(photoDraft), { kind: 'image' });
  return apiFetch(item.url, {
    method: item.method,
    body: JSON.stringify({ ...rest, file: id }),
    headers: { [IDEMPOTENCY_HEADER]: item.id },
  });
};

export function photosUrl(receipt: number): string {
  return `${API}/${String(receipt)}/photos/`;
}

export function visitUrl(receipt: number): string {
  return `${API}/${String(receipt)}/visit/`;
}

export function draftKey(receipt: number): string {
  return `receipt-visit:${String(receipt)}`;
}

export const MINE_KEY = 'receipts-mine';

export async function queuePhoto(
  receipt: number,
  slot: ReceiptPhotoSlotEnum,
  photo: Blob,
): Promise<QueuedSubmission> {
  const photoDraft = `receipt-photo:${String(receipt)}:${crypto.randomUUID()}`;
  await savePhoto(photoDraft, 'file', photo);
  return enqueue({
    url: photosUrl(receipt),
    method: 'POST',
    body: { slot, photoDraft } satisfies PhotoBody,
    draftKey: photoDraft,
  });
}

export interface PendingPhoto extends PhotoBody {
  id: string;
  refused: boolean;
}

/** Photos of this visit still on the device, oldest first. */
export function pendingPhotos(items: QueuedSubmission[], receipt: number): PendingPhoto[] {
  return items
    .filter((item) => item.url === photosUrl(receipt) && isPhoto(item.body))
    .map((item) => ({ id: item.id, refused: Boolean(item.error), ...(item.body as PhotoBody) }));
}

/**
 * Sends the queue now. A send already running would skip the newer items, so this waits
 * for it; the check and the start of the send happen in one step, so two callers never
 * both see the queue idle.
 */
export async function sendNow() {
  while (isSending()) await new Promise((resolve) => setTimeout(resolve, 50));
  return flush(visitSender);
}

/**
 * The queue's items, kept up to date; resends whenever the connection returns, and reads
 * the receipt screens again once something has been sent.
 */
export function useVisitQueue(): QueuedSubmission[] {
  const client = useQueryClient();
  const [items, setItems] = useState<QueuedSubmission[]>([]);
  const last = useRef(0);

  const apply = useCallback(
    (next: QueuedSubmission[]) => {
      if (next.length < last.current) {
        void client.invalidateQueries({
          predicate: (query) => String(query.queryKey[0]).startsWith(API),
        });
      }
      last.current = next.length;
      setItems(next);
    },
    [client],
  );

  useEffect(() => {
    const unsubscribe = subscribe(() => void queued().then(apply));
    void queued().then(apply);
    const stop = startAutoResend(visitSender);
    return () => {
      stop();
      unsubscribe();
    };
  }, [apply]);

  return items;
}

/** The technician's list: from the server, or the copy kept on the device when offline. */
export function useMine() {
  const query = useReceiptsMine({ query: { staleTime: 0, retry: false } });
  const [kept, setKept] = useState<ReceiptDetail[] | null>(null);
  const { data } = query;
  useEffect(() => {
    if (data) void saveDraft(MINE_KEY, data);
  }, [data]);
  useEffect(() => {
    let live = true;
    void loadDraft<ReceiptDetail[]>(MINE_KEY).then((draft) => {
      if (live) setKept(draft?.data ?? null);
    });
    return () => {
      live = false;
    };
  }, []);
  return { ...query, list: data ?? kept, offline: !data && kept !== null };
}
