// P3-T07: the chunked upload client (spec §5.2, D-058).
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { PART_TRIES, sha256Hex, uploadFile } from '@/lib/upload';
import { FakeApi, json } from '@/test/fakeApi';

const ID = '0b6f2d9e-1111-4222-8333-944455556666';
const PARTS = `/api/v1/uploads/${ID}/parts`;
// SHA-256 of "%PDF-1.7 demo" (13 bytes).
const BYTES = '%PDF-1.7 demo';
const HASH = '3a0104d0b2c88659f633f3714bdb0843cd4e31bec4b0d935cf5907ab80a7c1b8';

let api: FakeApi;

function file(): File {
  return new File([BYTES], 'تقرير.pdf', { type: 'application/pdf' });
}

function text(raw: unknown): Promise<string> {
  // jsdom's Blob is read by its own FileReader.
  return new Promise((resolve) => {
    const reader = new FileReader();
    reader.onload = () => resolve(typeof reader.result === 'string' ? reader.result : '');
    reader.readAsText(raw as Blob);
  });
}

beforeEach(() => {
  api = new FakeApi();
  api.on('POST /api/v1/uploads/', () =>
    json(201, { id: ID, part_size: 5, part_count: 3, expires_at: '2026-12-28T12:00:00Z' }),
  );
  for (const index of [0, 1, 2]) {
    api.on(`PUT ${PARTS}/${String(index)}/`, () => json(200, { received: index + 1 }));
  }
  api.on(`POST /api/v1/uploads/${ID}/complete/`, () =>
    json(201, { file: { id: 'f-1', name: 'تقرير.pdf', size: 13, kind: 'pdf' } }),
  );
  api.install();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('uploadFile', () => {
  it('hashes the whole file with SHA-256', async () => {
    expect(await sha256Hex(file())).toBe(HASH);
  });

  it('opens an upload, sends the parts in order and completes it', async () => {
    const progress: [number, number][] = [];
    const id = await uploadFile(file(), {
      kind: 'pdf',
      onProgress: (sent, total) => progress.push([sent, total]),
    });

    expect(id).toBe('f-1');
    const start = api.called('POST /api/v1/uploads/')[0]?.body as Record<string, unknown>;
    expect(start).toMatchObject({ name: 'تقرير.pdf', size: 13, kind: 'pdf' });
    expect(start.sha256).toBe(HASH);
    const parts = api.calls.filter((call) => call.method === 'PUT');
    expect(parts.map((call) => call.path)).toEqual([`${PARTS}/0/`, `${PARTS}/1/`, `${PARTS}/2/`]);
    expect(await Promise.all(parts.map((call) => text(call.raw)))).toEqual([
      '%PDF-',
      '1.7 d',
      'emo',
    ]);
    expect(parts[0]?.headers.get('Content-Type')).toBe('application/octet-stream');
    expect(progress).toEqual([
      [0, 3],
      [1, 3],
      [2, 3],
      [3, 3],
    ]);
    expect(api.called(`POST /api/v1/uploads/${ID}/complete/`)).toHaveLength(1);
  });

  it('sends a part again after a network error', async () => {
    let failures = 1;
    api.on(`PUT ${PARTS}/1/`, () => {
      if (failures > 0) {
        failures -= 1;
        return json(503, { code: 'server_error', detail: '' });
      }
      return json(200, { received: 2 });
    });
    await expect(uploadFile(file(), { kind: 'pdf' })).resolves.toBe('f-1');
    expect(api.called(`PUT ${PARTS}/1/`)).toHaveLength(2);
  });

  it(`gives up on a part after ${String(PART_TRIES)} tries`, async () => {
    api.on(`PUT ${PARTS}/0/`, () => json(500, { code: 'server_error', detail: '' }));
    await expect(uploadFile(file(), { kind: 'pdf' })).rejects.toMatchObject({ status: 500 });
    expect(api.called(`PUT ${PARTS}/0/`)).toHaveLength(PART_TRIES);
  });

  it('starts over once when the server finds a mismatch', async () => {
    let first = true;
    api.on(`POST /api/v1/uploads/${ID}/complete/`, () => {
      if (first) {
        first = false;
        return json(409, { code: 'upload_incomplete', detail: '' });
      }
      return json(201, { file: { id: 'f-2' } });
    });
    await expect(uploadFile(file(), { kind: 'pdf' })).resolves.toBe('f-2');
    expect(api.called('POST /api/v1/uploads/')).toHaveLength(2);
  });

  it('does not retry an answer about the part itself', async () => {
    api.on(`PUT ${PARTS}/0/`, () => json(400, { code: 'upload_part_size', detail: '' }));
    await expect(uploadFile(file(), { kind: 'pdf' })).rejects.toMatchObject({ status: 400 });
    expect(api.called(`PUT ${PARTS}/0/`)).toHaveLength(1);
    expect(api.called('POST /api/v1/uploads/')).toHaveLength(1);
  });

  it('stops after the second mismatch', async () => {
    api.on(`PUT ${PARTS}/2/`, () => json(409, { code: 'upload_part_mismatch', detail: '' }));
    await expect(uploadFile(file(), { kind: 'pdf' })).rejects.toMatchObject({ status: 409 });
    expect(api.called('POST /api/v1/uploads/')).toHaveLength(2);
  });
});
