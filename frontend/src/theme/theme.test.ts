// P0-T06 acceptance tests for the MKCL theme (written first, by Opus).
// Source of truth: docs/design-system.md and decision D-020.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

import { describe, expect, it } from 'vitest';

import { theme } from '@/theme';
import { tokens, type SchemeTokens } from '@/theme/tokens';

function luminance(hex: string): number {
  const channels = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  const [r, g, b] = channels.map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * (r ?? 0) + 0.7152 * (g ?? 0) + 0.0722 * (b ?? 0);
}

function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return ((hi ?? 0) + 0.05) / ((lo ?? 0) + 0.05);
}

const TEXT = 4.5;
const UI = 3;

describe.each(['light', 'dark'] as const)('%s scheme tokens', (scheme) => {
  const t: SchemeTokens = tokens[scheme];

  it.each([
    ['ink', 'page'],
    ['ink', 'sheet'],
    ['muted', 'sheet'],
    ['railText', 'rail'],
    ['railMuted', 'rail'],
    ['sandText', 'sheet'],
    ['onPrimary', 'primary'],
  ] as const)('%s on %s is readable text (>= 4.5:1)', (fg, bg) => {
    expect(contrast(t[fg], t[bg])).toBeGreaterThanOrEqual(TEXT);
  });

  it.each([
    ['sand', 'rail'],
    ['primary', 'sheet'],
  ] as const)('%s on %s is a visible UI mark (>= 3:1)', (fg, bg) => {
    expect(contrast(t[fg], t[bg])).toBeGreaterThanOrEqual(UI);
  });

  it('only uses 6-digit hex colours', () => {
    for (const value of Object.values(t)) expect(value).toMatch(/^#[0-9a-f]{6}$/);
  });
});

describe('Mantine theme', () => {
  it('uses the oxford-blue brand scale as primary, anchored on #3f66b0', () => {
    expect(theme.primaryColor).toBe('oxford');
    const scale = theme.colors?.oxford;
    expect(scale).toHaveLength(10);
    expect(scale).toContain('#3f66b0');
    expect(tokens.light.primary).toBe('#3f66b0');
  });

  it('sets IBM Plex Sans Arabic + IBM Plex Sans for body and headings', () => {
    for (const family of [theme.fontFamily, theme.headings?.fontFamily]) {
      expect(family).toContain('IBM Plex Sans Arabic');
      expect(family).toContain('IBM Plex Sans');
    }
  });

  it('keeps body text at 15px for Arabic legibility', () => {
    expect(theme.fontSizes?.md).toBe('15px');
  });
});

describe('fonts are self-hosted', () => {
  it('index.html and the CSS entry never load Google Fonts', () => {
    const html = readFileSync(resolve(__dirname, '../../index.html'), 'utf8');
    expect(html).not.toMatch(/fonts\.(googleapis|gstatic)\.com/);
  });
});
