// The boring log model, its print layout, and the browser storage behind the trial tools.
import { afterEach, describe, expect, it } from 'vitest';

import { curveX, logRows, newBoring, newLayer, strataKind } from './boringLog';
import { LOG_KEY, logStore, SIEVE_KEY, sieveStore } from './storage';

afterEach(() => {
  localStorage.clear();
});

describe('boring log layout', () => {
  it('starts a boring as B-<n> with one empty layer', () => {
    const boring = newBoring(3);
    expect(boring.h.boring).toBe('B-3');
    expect(boring.layers).toHaveLength(1);
    expect(boring.layers[0]?.depth).toBe('');
  });

  it('sorts used layers by depth, ends each at the next, the last 1.2 m below', () => {
    const rows = logRows([
      newLayer({ depth: '2', uscs: 'SM', nval: '35' }),
      newLayer(),
      newLayer({ depth: '0', uscs: 'CL' }),
      newLayer({ depth: '0.5', desc: 'fill' }),
    ]);
    expect(rows.map((row) => [row.top, row.bottom, row.last])).toEqual([
      [0, 0.5, false],
      [0.5, 2, false],
      [2, 3.2, true],
    ]);
    // 74 px a metre, at least 44 px.
    expect(rows.map((row) => Math.round(row.height))).toEqual([44, 111, 89]);
    expect(rows[2]?.n).toBe(35);
    expect(rows[0]?.n).toBeNull();
  });

  it('places N on a 0–60 curve 168 px wide', () => {
    expect(curveX(30)).toBe(84);
    expect(curveX(90)).toBe(168);
    expect(curveX(-5)).toBe(0);
  });

  it.each([
    ['CL', 'clay'],
    ['oh', 'clay'],
    ['ML', 'silt'],
    ['SP-SC', 'sand'],
    ['GC', 'gravel'],
    ['ROCK', 'rock'],
    ['R', 'rock'],
    ['FILL', 'fill'],
    ['PT', 'peat'],
    ['', 'other'],
  ])('hatches %s as %s', (uscs, kind) => {
    expect(strataKind(uscs)).toBe(kind);
  });
});

describe('browser storage', () => {
  it('starts with one blank record and no seed data', () => {
    expect(sieveStore.load()).toMatchObject({ cur: 0, items: [{ id: 'S-1', boring: '' }] });
    expect(logStore.load()).toMatchObject({ cur: 0, items: [{ h: { boring: 'B-1' } }] });
  });

  it('saves under its own keys, without React keys, and reads back', () => {
    const book = logStore.load();
    const first = book.items[0];
    if (!first) throw new Error('no boring');
    first.h.location = 'موقع تجريبي';
    first.layers[0] = newLayer({ depth: '1', uscs: 'GC' });
    logStore.save(book);
    const stored = localStorage.getItem(LOG_KEY) ?? '';
    expect(stored).not.toContain('"key"');
    const again = logStore.load();
    expect(again.items[0]?.h.location).toBe('موقع تجريبي');
    expect(again.items[0]?.layers[0]).toMatchObject({ depth: '1', uscs: 'GC' });
  });

  it('starts over when the stored data cannot be read', () => {
    localStorage.setItem(SIEVE_KEY, '{not json');
    expect(sieveStore.load().items).toHaveLength(1);
    localStorage.setItem(
      SIEVE_KEY,
      JSON.stringify({ cur: 9, items: [{ id: 7, pass: { '2': 50 } }] }),
    );
    const book = sieveStore.load();
    expect(book.cur).toBe(0);
    expect(book.items[0]).toMatchObject({ id: '7', pass: { '2': '50' } });
  });
});
