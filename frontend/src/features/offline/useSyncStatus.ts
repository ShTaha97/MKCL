// The state behind the saved / sending / offline indicator (D-022, D-125).
import { useCallback, useEffect, useState } from 'react';

import { isSending, queued, subscribe, type QueuedSubmission } from './resendQueue';

export type SyncState = 'saved' | 'sending' | 'offline' | 'waiting' | 'refused';

export interface SyncStatus {
  state: SyncState;
  /** Submissions still on the device, refused ones included. */
  pending: number;
  refused: number;
}

export function syncState(online: boolean, sending: boolean, pending: number, refused: number) {
  if (sending) return 'sending';
  if (refused > 0) return 'refused';
  if (pending === 0) return 'saved';
  return online ? 'waiting' : 'offline';
}

export function useSyncStatus(): SyncStatus {
  const [online, setOnline] = useState(() => navigator.onLine);
  const [counts, setCounts] = useState({ pending: 0, refused: 0, sending: false });

  const apply = useCallback((items: QueuedSubmission[]) => {
    setCounts({
      pending: items.length,
      refused: items.filter((item) => item.error).length,
      sending: isSending(),
    });
  }, []);

  useEffect(() => {
    const goOnline = () => setOnline(true);
    const goOffline = () => setOnline(false);
    window.addEventListener('online', goOnline);
    window.addEventListener('offline', goOffline);
    const unsubscribe = subscribe(() => void queued().then(apply));
    void queued().then(apply);
    return () => {
      window.removeEventListener('online', goOnline);
      window.removeEventListener('offline', goOffline);
      unsubscribe();
    };
  }, [apply]);

  return {
    state: syncState(online, counts.sending, counts.pending, counts.refused),
    pending: counts.pending,
    refused: counts.refused,
  };
}
