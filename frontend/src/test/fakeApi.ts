// A tiny in-memory stand-in for the Django API, for component tests (P1-T09).
// Routes are matched by "METHOD /path/" (query string ignored). Unmatched calls fail
// the test loudly instead of hanging.
import { vi } from 'vitest';

import type { CurrentUser } from '@/api/generated/model';

export interface FakeCall {
  method: string;
  path: string;
  query: URLSearchParams;
  body: unknown;
  /** The body as sent, for bodies that are not JSON (upload parts). */
  raw: unknown;
  headers: Headers;
}

type Reply = { status?: number; body?: unknown; headers?: Record<string, string> };
type Handler = (call: FakeCall) => Reply;

export function json(status: number, body?: unknown, headers: Record<string, string> = {}): Reply {
  return { status, body, headers };
}

export function user(overrides: Partial<CurrentUser> = {}): CurrentUser {
  return {
    id: 1,
    username: 'nora',
    display_name: 'نورة',
    email: 'nora@example.com',
    is_admin: false,
    must_change_password: false,
    permissions: [],
    ...overrides,
  };
}

export class FakeApi {
  readonly calls: FakeCall[] = [];
  private readonly routes = new Map<string, Handler>();

  constructor() {
    // Sensible defaults: not signed in, no notifications, server healthy.
    this.on('GET /api/v1/auth/csrf/', () => json(204));
    // D-079: a visitor gets 204 No Content.
    this.on('GET /api/v1/auth/me/', () => json(204));
    this.on('GET /api/v1/health/', () =>
      json(200, { status: 'ok', checks: { database: 'ok', redis: 'ok', storage: 'ok' } }),
    );
    this.on('GET /api/v1/notifications/unread-count/', () => json(200, { unread: 0 }));
    this.on('GET /api/v1/notifications/', () => json(200, []));
    this.on('POST /api/v1/notifications/read-all/', () => json(204));
    this.on('POST /api/v1/auth/logout/', () => json(204));
    // The barcode section's home page shows its dashboard.
    this.on('GET /api/v1/barcode/dashboard/', () =>
      json(200, { reports: 0, by_status: {}, my_tasks: 0, customers: 0, projects: 0, users: 0 }),
    );
  }

  on(route: string, handler: Handler): this {
    this.routes.set(route, handler);
    return this;
  }

  /** Signed in as this user from now on (me, and login succeeds with it). */
  signedIn(current: CurrentUser): this {
    this.on('GET /api/v1/auth/me/', () => json(200, current));
    return this;
  }

  called(route: string): FakeCall[] {
    return this.calls.filter((c) => `${c.method} ${c.path}` === route);
  }

  install(): void {
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL, init: RequestInit = {}) => {
        const href = input instanceof Request ? input.url : input.toString();
        const url = new URL(href, 'http://localhost');
        const method = (init.method ?? 'GET').toUpperCase();
        const raw = typeof init.body === 'string' ? init.body : undefined;
        const call: FakeCall = {
          method,
          path: url.pathname,
          query: url.searchParams,
          body: raw === undefined ? undefined : (JSON.parse(raw) as unknown),
          raw: init.body,
          headers: new Headers(init.headers),
        };
        this.calls.push(call);
        const handler = this.routes.get(`${method} ${url.pathname}`);
        if (handler === undefined) {
          return Promise.reject(new Error(`FakeApi: no route for ${method} ${url.pathname}`));
        }
        const reply = handler(call);
        const status = reply.status ?? 200;
        const text = reply.body === undefined ? null : JSON.stringify(reply.body);
        return Promise.resolve(
          new Response(status === 204 ? null : text, {
            status,
            headers: { 'Content-Type': 'application/json', ...reply.headers },
          }),
        );
      }),
    );
  }
}

/** Puts the browser at this path before <App /> renders. */
export function goto(path: string): void {
  window.history.pushState({}, '', path);
}
