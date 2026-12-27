// P0-T05 acceptance tests for the app skeleton (written first, by Opus).
// P1-T09: the app now needs a signed-in user; these run signed in.
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json, user } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

let api: FakeApi;

beforeEach(() => {
  api = new FakeApi();
  api.signedIn(user({ permissions: ['barcode.access'] }));
  api.install();
  sessionStorage.clear();
  goto('/');
});

afterEach(async () => {
  vi.unstubAllGlobals();
  await setLanguage('ar');
});

describe('App', () => {
  it('renders in Arabic, right-to-left, with the product name', async () => {
    renderApp(<App />);

    expect(await screen.findByRole('heading', { name: 'MKCL One' })).toBeInTheDocument();
    expect(document.documentElement.dir).toBe('rtl');
  });

  it('shows the server as online when the health endpoint is OK', async () => {
    renderApp(<App />);

    expect(await screen.findByText('الخادم متصل')).toBeInTheDocument();
    expect(api.called('GET /api/v1/health/').length).toBeGreaterThan(0);
  });

  it('shows the server as unavailable when the health endpoint returns 503', async () => {
    api.on('GET /api/v1/health/', () =>
      json(503, { status: 'error', checks: { database: 'error', redis: 'ok', storage: 'ok' } }),
    );
    renderApp(<App />);

    expect(await screen.findByText('الخادم غير متاح')).toBeInTheDocument();
  });

  it('switches the whole UI to English, left-to-right', async () => {
    const u = userEvent.setup();

    renderApp(<App />);
    await u.click(await screen.findByRole('button', { name: 'English' }));

    await waitFor(() => expect(document.documentElement.dir).toBe('ltr'));
    expect(await screen.findByText('Server online')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'العربية' })).toBeInTheDocument();
  });
});
