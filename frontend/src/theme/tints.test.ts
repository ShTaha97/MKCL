// D-031: the solid tints stay readable.
import { describe, expect, it } from 'vitest';

import { contrastRatio } from '@/theme/contrast';
import { badgeTints, tokens } from '@/theme/tokens';

describe.each(['light', 'dark'] as const)('%s tints', (scheme) => {
  const { neutral, warning } = badgeTints[scheme];

  it.each([
    ['neutral label', neutral.fg, neutral.bg],
    ['warning label', warning.fg, warning.bg],
    ['alert body text', tokens[scheme].ink, warning.bg],
  ])('%s is at least 4.5:1', (_name, fg, bg) => {
    expect(contrastRatio(fg, bg)).toBeGreaterThanOrEqual(4.5);
  });
});
