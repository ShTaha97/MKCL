// P0-T05 acceptance tests for the app skeleton (written first, by Opus).
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { renderApp } from '@/test/render';

const fetchMock = vi.fn();

function health(status: number): Response {
  const ok = status === 200;
  return new Response(
    JSON.stringify({
      status: ok ? 'ok' : 'error',
      checks: { database: ok ? 'ok' : 'error', redis: 'ok', storage: 'ok' },
    }),
    { status, headers: { 'Content-Type': 'application/json' } },
  );
}

beforeEach(() => {
  vi.stubGlobal('fetch', fetchMock);
});

afterEach(async () => {
  vi.unstubAllGlobals();
  fetchMock.mockReset();
  await setLanguage('ar');
});

describe('App', () => {
  it('renders in Arabic, right-to-left, with the product name', async () => {
    fetchMock.mockResolvedValue(health(200));

    renderApp(<App />);

    expect(await screen.findByRole('heading', { name: 'MKCL One' })).toBeInTheDocument();
    expect(document.documentElement.dir).toBe('rtl');
  });

  it('shows the server as online when the health endpoint is OK', async () => {
    fetchMock.mockResolvedValue(health(200));

    renderApp(<App />);

    expect(await screen.findByText('الخادم متصل')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith('/api/v1/health/', expect.anything());
  });

  it('shows the server as unavailable when the health endpoint returns 503', async () => {
    fetchMock.mockResolvedValue(health(503));

    renderApp(<App />);

    expect(await screen.findByText('الخادم غير متاح')).toBeInTheDocument();
  });

  it('switches the whole UI to English, left-to-right', async () => {
    fetchMock.mockResolvedValue(health(200));
    const user = userEvent.setup();

    renderApp(<App />);
    await user.click(await screen.findByRole('button', { name: 'English' }));

    await waitFor(() => expect(document.documentElement.dir).toBe('ltr'));
    expect(await screen.findByText('Server online')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'العربية' })).toBeInTheDocument();
  });
});
