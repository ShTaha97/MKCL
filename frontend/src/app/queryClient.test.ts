import { describe, expect, it } from 'vitest';

import { ApiError } from '@/api/http';
import { createQueryClient } from '@/app/queryClient';

function retry(count: number, error: Error): boolean {
  const option = createQueryClient().getDefaultOptions().queries?.retry;
  if (typeof option !== 'function') throw new Error('retry must be a function');
  return option(count, error);
}

describe('createQueryClient', () => {
  it('does not retry client errors', () => {
    expect(retry(0, new ApiError(403, null))).toBe(false);
  });

  it('retries server and network errors twice', () => {
    for (const error of [new ApiError(503, null), new TypeError('network')]) {
      expect([0, 1, 2].map((count) => retry(count, error))).toEqual([true, true, false]);
    }
  });
});
