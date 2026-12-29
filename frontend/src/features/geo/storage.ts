// Where the trial tools keep their data: this browser's localStorage, as in the old system
// (D-147 #5). Screens only see `Store`, so a server can take its place later.
import { useCallback, useState } from 'react';

import {
  HEADER_FIELDS,
  LAYER_FIELDS,
  newBoring,
  newKey,
  PROJECT_FIELDS,
  type Boring,
  type Layer,
} from './boringLog';
import { SIEVE_SET, type Passing } from './sieve';

export interface Store<T> {
  load(): T;
  save(value: T): void;
}

export const SIEVE_KEY = 'mkcl.geo.sieve';
export const LOG_KEY = 'mkcl.geo.log';

/** A list of records and the one open on screen. */
export interface Book<T> {
  cur: number;
  items: T[];
}

export const SAMPLE_FIELDS = ['id', 'boring', 'depth', 'snum', 'll', 'pl'] as const;
export type SampleField = (typeof SAMPLE_FIELDS)[number];
export type SieveSample = Record<SampleField, string> & { key: string; pass: Passing };

export function newSample(n: number): SieveSample {
  return {
    key: newKey(),
    id: `S-${String(n)}`,
    boring: '',
    depth: '',
    snum: '',
    ll: '',
    pl: '',
    pass: {},
  };
}

function record(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}

function text(value: unknown): string {
  return typeof value === 'string' ? value : typeof value === 'number' ? String(value) : '';
}

function pick<K extends string>(raw: unknown, fields: readonly K[]): Record<K, string> {
  const source = record(raw);
  return Object.fromEntries(fields.map((field) => [field, text(source[field])])) as Record<
    K,
    string
  >;
}

function readSample(raw: unknown, index: number): SieveSample {
  const source = record(raw);
  const pass = record(source.pass);
  return {
    ...newSample(index + 1),
    ...pick(raw, SAMPLE_FIELDS),
    pass: Object.fromEntries(SIEVE_SET.map(({ mm }) => [String(mm), text(pass[String(mm)])])),
  };
}

function readLayer(raw: unknown): Layer {
  return { ...pick(raw, LAYER_FIELDS), key: newKey() };
}

function readBoring(raw: unknown, index: number): Boring {
  const source = record(raw);
  const reject = text(record(source.h).reject);
  const layers = Array.isArray(source.layers) ? source.layers.map(readLayer) : [];
  return {
    ...newBoring(index + 1),
    h: { ...pick(source.h, HEADER_FIELDS), reject: reject === 'Y' || reject === 'N' ? reject : '' },
    p: pick(source.p, PROJECT_FIELDS),
    layers,
  };
}

function withoutKey(value: unknown): Record<string, unknown> {
  const copy = { ...record(value) };
  delete copy.key;
  return copy;
}

/** A stored book, read defensively: anything unreadable starts over with one blank record. */
function bookStore<T extends { key: string }>(
  key: string,
  read: (raw: unknown, index: number) => T,
  fresh: () => T,
): Store<Book<T>> {
  const empty = (): Book<T> => ({ cur: 0, items: [fresh()] });
  return {
    load() {
      let raw: unknown;
      try {
        raw = JSON.parse(localStorage.getItem(key) ?? 'null');
      } catch {
        return empty();
      }
      const source = record(raw);
      if (!Array.isArray(source.items) || source.items.length === 0) return empty();
      const items = source.items.map(read);
      const cur = typeof source.cur === 'number' ? source.cur : 0;
      return { cur: Math.min(Math.max(0, Math.trunc(cur)), items.length - 1), items };
    },
    save(value) {
      // React keys are not data.
      const items = value.items.map((item) => {
        const copy = withoutKey(item);
        if (Array.isArray(copy.layers)) copy.layers = copy.layers.map(withoutKey);
        return copy;
      });
      try {
        localStorage.setItem(key, JSON.stringify({ cur: value.cur, items }));
      } catch {
        // A full or blocked storage keeps the screen working for this visit.
      }
    },
  };
}

export const sieveStore: Store<Book<SieveSample>> = bookStore(SIEVE_KEY, readSample, () =>
  newSample(1),
);
export const logStore: Store<Book<Boring>> = bookStore(LOG_KEY, readBoring, () => newBoring(1));

/** A store's value as React state; every change is saved. */
export function useStored<T>(store: Store<T>): [T, (update: (previous: T) => T) => void] {
  const [value, setValue] = useState(() => store.load());
  const update = useCallback(
    (change: (previous: T) => T) => {
      setValue((previous) => {
        const next = change(previous);
        store.save(next);
        return next;
      });
    },
    [store],
  );
  return [value, update];
}
