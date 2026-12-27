// P1-T09: the notifications screen (spec §4.4; D-063..D-065). Written first, by Opus.
// Route /notifications. Lists newest first; text comes from the kind
// ("system.notice" shows params.text). Opening the screen marks what it showed as
// read: POST read-all/ {up_to: newest id shown}; the badge then shows no count.
import { screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json, user } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

let api: FakeApi;

function note(id: number, text: string, read = false) {
  return {
    id,
    kind: 'system.notice',
    params: { text },
    target_type: '',
    target_id: '',
    created_at: '2026-12-27T09:30:00+03:00',
    read,
  };
}

beforeEach(() => {
  api = new FakeApi();
  api.install();
  sessionStorage.setItem('mkcl.section', 'barcode');
  api.signedIn(user({ permissions: ['barcode.access'] }));
  goto('/notifications');
});

afterEach(async () => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
  await setLanguage('ar');
});

describe('NotificationsPage', () => {
  it('lists the notifications newest first', async () => {
    api.on('GET /api/v1/notifications/', () =>
      json(200, [note(9, 'الأحدث'), note(4, 'الأقدم', true)]),
    );
    renderApp(<App />);
    expect(await screen.findByRole('heading', { name: 'الإشعارات' })).toBeInTheDocument();
    const items = await screen.findAllByRole('listitem');
    expect(items[0]).toHaveTextContent('الأحدث');
    expect(items[1]).toHaveTextContent('الأقدم');
  });

  it('marks what it showed as read, and clears the badge', async () => {
    let unread = 2;
    api.on('GET /api/v1/notifications/unread-count/', () => json(200, { unread }));
    api.on('GET /api/v1/notifications/', () => json(200, [note(9, 'a'), note(4, 'b')]));
    api.on('POST /api/v1/notifications/read-all/', (call) => {
      expect(call.body).toEqual({ up_to: 9 });
      unread = 0;
      return json(204);
    });
    renderApp(<App />);
    await waitFor(() => expect(api.called('POST /api/v1/notifications/read-all/')).toHaveLength(1));
    expect(await screen.findByRole('link', { name: 'الإشعارات' })).toBeInTheDocument();
  });

  it('does not mark anything when the list is empty', async () => {
    renderApp(<App />);
    expect(await screen.findByText('لا توجد إشعارات.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/notifications/read-all/')).toHaveLength(0);
  });

  it('shows dates with Latin digits (D-033)', async () => {
    api.on('GET /api/v1/notifications/', () => json(200, [note(9, 'a')]));
    renderApp(<App />);
    expect(await screen.findByText(/2026-12-27/)).toBeInTheDocument();
  });
});
