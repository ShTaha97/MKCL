// Chunked upload (D-021, D-058, spec §5.2): hash the whole file, open an upload, send
// the parts in order, then complete it. The server accepts an identical part sent twice,
// so a part that failed on the network is simply sent again. When the server discards
// the upload because something does not match (RESTART_CODES), it is started over once.
import { uploadsComplete, uploadsCreate, uploadsPartUpdate } from '@/api/generated/uploads/uploads';
import type { KindEnum } from '@/api/generated/model';
import { ApiError } from '@/api/http';
import { errorCode } from '@/i18n/errors';

/** Tries per part before giving up (network errors and 5xx only). */
export const PART_TRIES = 3;

/** Mismatches after which a fresh upload can succeed: size/hash, a part, the order. */
const RESTART_CODES = new Set(['upload_incomplete', 'upload_part_mismatch', 'upload_out_of_order']);

export interface UploadOptions {
  kind: KindEnum;
  /** Parts sent so far, out of the total. */
  onProgress?: (sent: number, total: number) => void;
}

async function readBytes(blob: Blob): Promise<ArrayBuffer> {
  // jsdom's Blob has no arrayBuffer(); a Response reads any Blob.
  return typeof blob.arrayBuffer === 'function'
    ? blob.arrayBuffer()
    : new Response(blob).arrayBuffer();
}

/** The SHA-256 of the bytes as lowercase hex (WebCrypto). */
export async function sha256Hex(blob: Blob): Promise<string> {
  const digest = await crypto.subtle.digest('SHA-256', await readBytes(blob));
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, '0')).join('');
}

function retryable(error: unknown): boolean {
  // A 4xx is the server's answer about this part: sending it again changes nothing.
  return !(error instanceof ApiError) || error.status >= 500;
}

async function sendPart(id: string, index: number, part: Blob): Promise<void> {
  for (let attempt = 1; ; attempt += 1) {
    try {
      await uploadsPartUpdate(id, index, part);
      return;
    } catch (error) {
      if (attempt >= PART_TRIES || !retryable(error)) throw error;
    }
  }
}

async function uploadOnce(file: File, hash: string, options: UploadOptions): Promise<string> {
  const session = await uploadsCreate({
    name: file.name,
    size: file.size,
    sha256: hash,
    kind: options.kind,
  });
  options.onProgress?.(0, session.part_count);
  for (let index = 0; index < session.part_count; index += 1) {
    const start = index * session.part_size;
    await sendPart(session.id, index, file.slice(start, start + session.part_size));
    options.onProgress?.(index + 1, session.part_count);
  }
  const done = await uploadsComplete(session.id);
  return done.file.id;
}

/** Uploads the file and returns the stored file's id. */
export async function uploadFile(file: File, options: UploadOptions): Promise<string> {
  const hash = await sha256Hex(file);
  try {
    return await uploadOnce(file, hash, options);
  } catch (error) {
    // One fresh start, then the error stands.
    if (!RESTART_CODES.has(errorCode(error) ?? '')) throw error;
    return uploadOnce(file, hash, options);
  }
}
