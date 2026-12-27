// The one transport for the API, used by the orval-generated client (D-008, D-017).
import i18n from '@/i18n';

const UNSAFE_METHODS = new Set(['POST', 'PUT', 'PATCH', 'DELETE']);

export class ApiError extends Error {
  readonly status: number;
  readonly body: unknown;

  constructor(status: number, body: unknown) {
    super(`API request failed with status ${String(status)}`);
    this.name = 'ApiError';
    this.status = status;
    this.body = body;
  }
}

// Picked up by orval as the error type of the generated hooks.
export type ErrorType<Body> = ApiError & { body: Body };

function readCookie(name: string): string | undefined {
  const prefix = `${name}=`;
  const pair = document.cookie.split('; ').find((entry) => entry.startsWith(prefix));
  return pair === undefined ? undefined : decodeURIComponent(pair.slice(prefix.length));
}

function parseErrorBody(text: string): unknown {
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return text;
  }
}

function buildHeaders(options: RequestInit): Headers {
  const headers = new Headers(options.headers);
  if (!headers.has('Accept')) headers.set('Accept', 'application/json');
  headers.set('Accept-Language', i18n.language);
  if (typeof options.body === 'string' && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  if (UNSAFE_METHODS.has((options.method ?? 'GET').toUpperCase())) {
    const token = readCookie('csrftoken');
    if (token !== undefined) headers.set('X-CSRFToken', token);
    // The server refuses writes without it (D-061).
    headers.set('X-MKCL', '1');
  }
  return headers;
}

export async function apiFetch<T>(url: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(url, {
    ...options,
    credentials: 'same-origin',
    headers: buildHeaders(options),
  });
  const text = await response.text();

  if (!response.ok) throw new ApiError(response.status, parseErrorBody(text));

  return (text === '' ? undefined : JSON.parse(text)) as T;
}
