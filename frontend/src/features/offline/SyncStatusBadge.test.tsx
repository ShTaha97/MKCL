// P5-T04: the saved / offline indicator follows the device queue and the connection.
import 'fake-indexeddb/auto';

import { act, render, screen } from '@testing-library/react';
import { IDBFactory } from 'fake-indexeddb';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { AppProviders } from '@/app/providers';
import { createQueryClient } from '@/app/queryClient';

import { resetStores } from './draftStore';
import { enqueue } from './resendQueue';
import { SyncStatusBadge } from './SyncStatusBadge';

beforeEach(() => {
  globalThis.indexedDB = new IDBFactory();
  resetStores();
});

afterEach(() => {
  vi.restoreAllMocks();
});

function show() {
  render(
    <AppProviders queryClient={createQueryClient()}>
      <SyncStatusBadge />
    </AppProviders>,
  );
}

describe('sync status badge', () => {
  it('says everything was sent when the queue is empty', async () => {
    show();
    expect(await screen.findByRole('status')).toHaveTextContent('كل شيء أُرسل');
  });

  it('counts what waits on the device, and says when offline', async () => {
    show();
    await act(async () => {
      await enqueue({ url: '/api/v1/lab/inbox/', method: 'POST', body: { text: 'تجريبي' } });
    });
    expect(await screen.findByText('محفوظ على الجهاز (1) بانتظار الإرسال')).toBeInTheDocument();
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    act(() => {
      window.dispatchEvent(new Event('offline'));
    });
    expect(await screen.findByText('غير متصل: محفوظ على الجهاز (1)')).toBeInTheDocument();
    act(() => {
      window.dispatchEvent(new Event('online'));
    });
    expect(await screen.findByText('محفوظ على الجهاز (1) بانتظار الإرسال')).toBeInTheDocument();
  });
});
