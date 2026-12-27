// P0-T05 acceptance tests for the API transport (written first, by Opus).
// D-008: same-origin session cookie + Django CSRF token; no tokens in JS storage.
// D-007: the server localises messages from Accept-Language.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { ApiError, apiFetch } from '@/api/http';
import { setLanguage } from '@/i18n';

const fetchMock = vi.fn();

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

function sentHeaders(): Headers {
  const init = fetchMock.mock.calls[0]?.[1] as RequestInit;
  return new Headers(init.headers);
}

beforeEach(() => {
  vi.stubGlobal('fetch', fetchMock);
  document.cookie = 'csrftoken=abc123; path=/';
});

afterEach(async () => {
  vi.unstubAllGlobals();
  fetchMock.mockReset();
  document.cookie = 'csrftoken=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/';
  await setLanguage('ar');
});

describe('apiFetch', () => {
  it('returns the parsed JSON body on success', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ status: 'ok' }));

    await expect(apiFetch('/api/v1/health/', { method: 'GET' })).resolves.toEqual({
      status: 'ok',
    });
  });

  it('sends the session cookie same-origin only', async () => {
    fetchMock.mockResolvedValue(jsonResponse({}));

    await apiFetch('/api/v1/health/', { method: 'GET' });

    const init = fetchMock.mock.calls[0]?.[1] as RequestInit;
    expect(init.credentials).toBe('same-origin');
  });

  it('does not send the CSRF token on safe methods', async () => {
    fetchMock.mockResolvedValue(jsonResponse({}));

    await apiFetch('/api/v1/health/', { method: 'GET' });

    expect(sentHeaders().has('X-CSRFToken')).toBe(false);
  });

  it.each(['POST', 'PUT', 'PATCH', 'DELETE'])(
    'sends the Django CSRF token from the cookie on %s',
    async (method) => {
      fetchMock.mockResolvedValue(jsonResponse({}));

      await apiFetch('/api/v1/anything/', { method });

      expect(sentHeaders().get('X-CSRFToken')).toBe('abc123');
    },
  );

  // D-061: the server refuses writes without it (third anti-forgery layer).
  it.each(['POST', 'PUT', 'PATCH', 'DELETE'])('sends X-MKCL: 1 on %s', async (method) => {
    fetchMock.mockResolvedValue(jsonResponse({}));

    await apiFetch('/api/v1/anything/', { method });

    expect(sentHeaders().get('X-MKCL')).toBe('1');
  });

  it('does not send X-MKCL on safe methods', async () => {
    fetchMock.mockResolvedValue(jsonResponse({}));

    await apiFetch('/api/v1/health/');

    expect(sentHeaders().has('X-MKCL')).toBe(false);
  });

  it('sends the current UI language', async () => {
    fetchMock.mockResolvedValue(jsonResponse({}));
    await setLanguage('en');

    await apiFetch('/api/v1/health/', { method: 'GET' });

    expect(sentHeaders().get('Accept-Language')).toBe('en');
  });

  it('throws ApiError with status and body on a non-2xx response', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ code: 'forbidden', message: 'x' }, 403));

    const error = await apiFetch('/api/v1/x/', { method: 'GET' }).catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(403);
    expect((error as ApiError).body).toEqual({ code: 'forbidden', message: 'x' });
  });

  it('returns undefined for 204 No Content', async () => {
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }));

    await expect(apiFetch('/api/v1/x/', { method: 'DELETE' })).resolves.toBeUndefined();
  });
});
