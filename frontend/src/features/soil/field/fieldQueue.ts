// The driller's submissions through the resend queue (D-125). JSON submissions go as
// they are; a photo is kept on the device as a blob, and only when it is sent is it
// uploaded (chunked, SHA-256) and attached. Every submission carries its Idempotency-Key,
// so a resend after a lost answer never makes a second record.
import { useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useRef, useState } from 'react';

import { ApiError, apiFetch } from '@/api/http';
import { loadPhotos, savePhoto } from '@/features/offline/draftStore';
import {
  enqueue,
  flush,
  IDEMPOTENCY_HEADER,
  queued,
  sendWithKey,
  startAutoResend,
  subscribe,
  type QueuedSubmission,
  type Sender,
} from '@/features/offline/resendQueue';
import { uploadFile } from '@/lib/upload';

const API = '/api/v1/soil/field';

export interface PhotoBody {
  slot: 'N' | 'S' | 'E' | 'W' | 'B';
  borehole: string;
  /** The draft key the blob is kept under. */
  photoDraft: string;
}

function isPhoto(body: unknown): body is PhotoBody {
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

export const fieldSender: Sender = async (item) => {
  if (!isPhoto(item.body)) return sendWithKey(item);
  const { slot, borehole, photoDraft } = item.body;
  const id = await uploadFile(await photoFile(photoDraft), { kind: 'image' });
  return apiFetch(item.url, {
    method: item.method,
    body: JSON.stringify({ slot, borehole, file: id }),
    headers: { [IDEMPOTENCY_HEADER]: item.id },
  });
};

export function arrivedUrl(stop: number): string {
  return `${API}/stops/${String(stop)}/arrived/`;
}

export function problemUrl(stop: number): string {
  return `${API}/stops/${String(stop)}/problem/`;
}

export function logUrl(log: number, part = ''): string {
  return `${API}/logs/${String(log)}/${part}`;
}

export async function queuePhoto(
  log: number,
  slot: PhotoBody['slot'],
  borehole: string,
  photo: Blob,
): Promise<QueuedSubmission> {
  const photoDraft = `soil-photo:${String(log)}:${crypto.randomUUID()}`;
  await savePhoto(photoDraft, 'file', photo);
  return enqueue({
    url: logUrl(log, 'photos/'),
    method: 'POST',
    body: { slot, borehole, photoDraft } satisfies PhotoBody,
    draftKey: photoDraft,
  });
}

/** Photos of this log still on the device, oldest first. */
export function pendingPhotos(items: QueuedSubmission[], log: number) {
  return items
    .filter((item) => item.url === logUrl(log, 'photos/') && isPhoto(item.body))
    .map((item) => ({ id: item.id, refused: Boolean(item.error), ...(item.body as PhotoBody) }));
}

export function sendNow() {
  return flush(fieldSender);
}

/**
 * The queue's items, kept up to date; resends whenever the connection returns, and reads
 * the soil screens again once something has been sent.
 */
export function useFieldQueue(): QueuedSubmission[] {
  const client = useQueryClient();
  const [items, setItems] = useState<QueuedSubmission[]>([]);
  const last = useRef(0);

  const apply = useCallback(
    (next: QueuedSubmission[]) => {
      // Something was sent: the server's copy has changed.
      if (next.length < last.current) {
        void client.invalidateQueries({
          predicate: (query) => String(query.queryKey[0]).startsWith('/api/v1/soil/'),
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
    const stop = startAutoResend(fieldSender);
    return () => {
      stop();
      unsubscribe();
    };
  }, [apply]);

  return items;
}
