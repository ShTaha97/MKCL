// Scheme colours from docs/design-system.md §2. Change them there first.
export type SchemeTokens = Record<
  | 'page'
  | 'sheet'
  | 'ink'
  | 'muted'
  | 'border'
  | 'rail'
  | 'railText'
  | 'railMuted'
  | 'sand'
  | 'sandText'
  | 'primary'
  | 'onPrimary',
  string
>;

export const tokens: { light: SchemeTokens; dark: SchemeTokens } = {
  light: {
    page: '#eceae5',
    sheet: '#ffffff',
    ink: '#1a2130',
    muted: '#5a6273',
    border: '#d7d3ca',
    rail: '#14233f',
    railText: '#d9e1f0',
    railMuted: '#93a3c2',
    sand: '#c49a5a',
    sandText: '#7d5a22',
    primary: '#3f66b0',
    onPrimary: '#ffffff',
  },
  dark: {
    page: '#0e1424',
    sheet: '#161e31',
    ink: '#e4e8f1',
    muted: '#9aa4b8',
    border: '#2a3550',
    rail: '#0a1020',
    railText: '#d9e1f0',
    railMuted: '#93a3c2',
    sand: '#d4b078',
    sandText: '#d4b078',
    primary: '#7d9fe0',
    onPrimary: '#0e1424',
  },
};

type Tint = { bg: string; fg: string };

// Badge and alert tints that Mantine's scales cannot express (D-031).
export const badgeTints: Record<'light' | 'dark', { neutral: Tint; warning: Tint }> = {
  light: {
    neutral: { bg: '#d6d2c9', fg: '#1a2130' },
    warning: { bg: '#f4e3c3', fg: '#4d3512' },
  },
  dark: {
    neutral: { bg: '#474f62', fg: '#f2f4f9' },
    warning: { bg: '#583d08', fg: '#ffe2a1' },
  },
};
