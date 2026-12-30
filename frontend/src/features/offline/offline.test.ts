// P5-T04: drafts, photos and the idempotent resend queue, on fake IndexedDB.
import 'fake-indexeddb/auto';

import { IDBFactory } from 'fake-indexeddb';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { ApiError } from '@/api/http';

import {
  deleteDraft,
  listDrafts,
  loadDraft,
  loadPhotos,
  resetStores,
  saveDraft,
  savePhoto,
} from './draftStore';
import {
  discard,
  enqueue,
  flush,
  IDEMPOTENCY_HEADER,
  queued,
  sendWithKey,
  startAutoResend,
  subscribe,
} from './resendQueue';
import { syncState } from './useSyncStatus';

beforeEach(() => {
  // A fresh, empty IndexedDB for every case.
  globalThis.indexedDB = new IDBFactory();
  resetStores();
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('drafts', () => {
  it('saves, lists, reloads and deletes drafts with their photos', async () => {
    await saveDraft('mg-1', { boreholes: 3 });
    await saveDraft('mg-2', { boreholes: 1 });
    await savePhoto('mg-1', 'north', new Blob(['n']));
    await savePhoto('mg-1', 'south', new Blob(['s']));
    await savePhoto('mg-2', 'north', new Blob(['other']));

    expect((await loadDraft<{ boreholes: number }>('mg-1'))?.data.boreholes).toBe(3);
    expect((await listDrafts()).map((draft) => draft.key).sort()).toEqual(['mg-1', 'mg-2']);
    expect(Object.keys(await loadPhotos('mg-1')).sort()).toEqual(['north', 'south']);

    await deleteDraft('mg-1');
    expect(await loadDraft('mg-1')).toBeUndefined();
    expect(await loadPhotos('mg-1')).toEqual({});
    expect(Object.keys(await loadPhotos('mg-2'))).toEqual(['north']);
  });
});

describe('resend queue', () => {
  const body = { log: 'تجريبي' };

  it('sends oldest first, once, and deletes the draft when accepted', async () => {
    await saveDraft('mg-1', body);
    const first = await enqueue({ url: '/api/v1/x/', method: 'POST', body, draftKey: 'mg-1' });
    const second = await enqueue({ url: '/api/v1/y/', method: 'POST', body });
    const sent: string[] = [];
    const result = await flush((item) => {
      sent.push(item.id);
      return Promise.resolve();
    });
    expect(sent).toEqual([first.id, second.id]);
    expect(result).toEqual({ sent: 2, failed: 0, remaining: 0 });
    expect(await queued()).toEqual([]);
    expect(await loadDraft('mg-1')).toBeUndefined();
  });

  it('stops at a network failure and keeps the order for the next try', async () => {
    const first = await enqueue({ url: '/a/', method: 'POST', body });
    await enqueue({ url: '/b/', method: 'POST', body });
    const send = vi.fn(() => Promise.reject(new TypeError('offline')));
    const result = await flush(send);
    expect(send).toHaveBeenCalledTimes(1);
    expect(result).toEqual({ sent: 0, failed: 0, remaining: 2 });
    const [kept] = await queued();
    expect(kept?.id).toBe(first.id);
    expect(kept?.attempts).toBe(1);
  });

  it('retries server faults but marks refusals and skips them', async () => {
    await enqueue({ url: '/refused/', method: 'POST', body });
    await enqueue({ url: '/busy/', method: 'POST', body });
    const result = await flush((item) =>
      Promise.reject(new ApiError(item.url === '/refused/' ? 400 : 503, { code: 'invalid' })),
    );
    expect(result).toEqual({ sent: 0, failed: 1, remaining: 1 });
    const items = await queued();
    expect(items.find((item) => item.url === '/refused/')?.error?.status).toBe(400);
    expect(items.find((item) => item.url === '/busy/')?.error).toBeUndefined();

    // A refused one is not sent again; it waits for the person.
    const send = vi.fn(() => Promise.resolve());
    await flush(send);
    expect(send).toHaveBeenCalledTimes(1);
    const refused = (await queued())[0];
    expect(refused?.url).toBe('/refused/');
    await discard(refused?.id ?? '');
    expect(await queued()).toEqual([]);
  });

  it('sends the idempotency key with each submission', async () => {
    const fetchMock = vi.fn(() => Promise.resolve(new Response('{}', { status: 201 })));
    vi.stubGlobal('fetch', fetchMock);
    const item = await enqueue({ url: '/api/v1/lab/inbox/', method: 'POST', body });
    await sendWithKey(item);
    const [, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    const headers = new Headers(init.headers);
    expect(headers.get(IDEMPOTENCY_HEADER)).toBe(item.id);
    expect(headers.get('X-MKCL')).toBe('1');
    expect(init.body).toBe(JSON.stringify(body));
  });

  it('resends when the connection returns and tells listeners', async () => {
    const listener = vi.fn();
    const unsubscribe = subscribe(listener);
    await enqueue({ url: '/a/', method: 'POST', body });
    const send = vi.fn(() => Promise.resolve());
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    const stop = startAutoResend(send);
    expect(send).not.toHaveBeenCalled();
    window.dispatchEvent(new Event('online'));
    await vi.waitFor(() => expect(send).toHaveBeenCalledTimes(1));
    await vi.waitFor(async () => expect(await queued()).toEqual([]));
    stop();
    unsubscribe();
    expect(listener).toHaveBeenCalled();
  });

  it('does not run two flushes at once', async () => {
    await enqueue({ url: '/a/', method: 'POST', body });
    let release: () => void = () => undefined;
    const slow = () =>
      new Promise<void>((resolve) => {
        release = resolve;
      });
    const running = flush(slow);
    await vi.waitFor(() => expect(release).not.toBe(undefined));
    const second = await flush(() => Promise.resolve());
    expect(second.sent).toBe(0);
    release();
    expect((await running).sent).toBe(1);
  });
});

describe('sync state', () => {
  it.each([
    [true, true, 1, 0, 'sending'],
    [true, false, 1, 1, 'refused'],
    [true, false, 0, 0, 'saved'],
    [false, false, 0, 0, 'saved'],
    [true, false, 2, 0, 'waiting'],
    [false, false, 2, 0, 'offline'],
  ] as const)('online %s sending %s pending %s refused %s -> %s', (...args) => {
    const [online, sending, pending, refused, expected] = args;
    expect(syncState(online, sending, pending, refused)).toBe(expected);
  });
});
