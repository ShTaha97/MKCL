// The Mantine side of docs/design-system.md: scales, type, radius and scheme variables.
import {
  alpha,
  createTheme,
  defaultVariantColorsResolver,
  type CSSVariablesResolver,
  type MantineColorsTuple,
  type VariantColorsResolver,
} from '@mantine/core';

import buttonClasses from '@/theme/button.module.css';
import { badgeTints, tokens, type SchemeTokens } from '@/theme/tokens';

// Shade 6 is the light-scheme primary and shade 4 the dark-scheme primary.
const oxford: MantineColorsTuple = [
  '#eef2fa',
  '#dbe3f3',
  '#b4c4e6',
  '#98afe0',
  '#7d9fe0',
  '#5b81c8',
  '#3f66b0',
  '#355796',
  '#2b477b',
  '#1f345c',
];
const teal: MantineColorsTuple = [
  '#e3f5f3',
  '#c5eae6',
  '#9bd9d2',
  '#6cc4bb',
  '#45ada4',
  '#2b958d',
  '#1c7a73',
  '#16655f',
  '#11514c',
  '#0b3a37',
];
const clay: MantineColorsTuple = [
  '#fcece8',
  '#f8d5cc',
  '#eeb0a1',
  '#e59483',
  '#de7a63',
  '#c4523a',
  '#ad432e',
  '#903625',
  '#742b1e',
  '#561f15',
];
const sand: MantineColorsTuple = [
  '#faf2e3',
  '#f4e3c3',
  '#e9cd98',
  '#dcba7e',
  '#d4b078',
  '#c49a5a',
  '#a47d42',
  '#7d5a22',
  '#69491b',
  '#4d3512',
];
const green: MantineColorsTuple = [
  '#e8f6e9',
  '#cdeccf',
  '#a6dcaa',
  '#7cc983',
  '#55b35f',
  '#399c45',
  '#2a8237',
  '#226a2d',
  '#1c5625',
  '#133d1a',
];
// Mantine builds dark surfaces from this scale; aligned with the dark tokens.
const dark: MantineColorsTuple = [
  tokens.dark.ink,
  '#c3cbdb',
  tokens.dark.muted,
  '#7a859c',
  tokens.dark.border,
  '#222c45',
  tokens.dark.sheet,
  tokens.dark.page,
  tokens.dark.rail,
  '#070b16',
];

const fontFamily = "'IBM Plex Sans Arabic', 'IBM Plex Sans', system-ui, sans-serif";

// Filled controls take their label colour from the scheme: white in light, navy in dark.
const variantColorResolver: VariantColorsResolver = (input) => {
  const resolved = defaultVariantColorsResolver(input);
  const color = input.color ?? input.theme.primaryColor;
  if (input.variant === 'filled' && color in input.theme.colors) {
    return { ...resolved, color: 'var(--mantine-primary-color-contrast)' };
  }
  return resolved;
};

const controlSize = { defaultProps: { size: 'md' } };

export const theme = createTheme({
  primaryColor: 'oxford',
  primaryShade: { light: 6, dark: 4 },
  colors: { oxford, teal, clay, sand, green, dark },
  black: tokens.light.ink,
  white: tokens.light.sheet,
  variantColorResolver,
  fontFamily,
  fontSizes: { xs: '12px', sm: '13px', md: '15px', lg: '18px', xl: '22px' },
  lineHeights: { xs: '1.5', sm: '1.55', md: '1.6', lg: '1.6', xl: '1.6' },
  headings: {
    fontFamily,
    fontWeight: '600',
    sizes: {
      h1: { fontSize: '34px', lineHeight: '1.25' },
      h2: { fontSize: '28px', lineHeight: '1.25' },
      h3: { fontSize: '22px', lineHeight: '1.25' },
      h4: { fontSize: '18px', lineHeight: '1.25' },
    },
  },
  defaultRadius: 6,
  radius: { xs: '4px', sm: '4px', md: '6px' },
  // No drop shadows (design principle 3): overlays rely on their borders.
  shadows: { xs: 'none', sm: 'none', md: 'none', lg: 'none', xl: 'none' },
  cursorType: 'pointer',
  focusRing: 'auto',
  respectReducedMotion: true,
  components: {
    Button: { ...controlSize, classNames: buttonClasses },
    TextInput: controlSize,
    Textarea: controlSize,
    Select: controlSize,
    Alert: {
      styles: {
        title: { fontSize: 'var(--mantine-font-size-md)' },
        message: { fontSize: 'var(--mantine-font-size-md)' },
      },
    },
  },
});

function schemeVariables(t: SchemeTokens): Record<string, string> {
  return {
    '--mkcl-page': t.page,
    '--mkcl-sheet': t.sheet,
    '--mkcl-ink': t.ink,
    '--mkcl-muted': t.muted,
    '--mkcl-border': t.border,
    '--mkcl-rail': t.rail,
    '--mkcl-rail-text': t.railText,
    '--mkcl-rail-muted': t.railMuted,
    '--mkcl-sand': t.sand,
    '--mkcl-sand-text': t.sandText,
    '--mantine-color-text': t.ink,
    '--mantine-color-body': t.sheet,
    '--mantine-color-dimmed': t.muted,
    '--mantine-color-placeholder': t.muted,
    '--mantine-color-anchor': t.primary,
    '--mantine-color-default': t.sheet,
    '--mantine-color-default-color': t.ink,
    '--mantine-color-default-border': t.border,
    '--mantine-primary-color-contrast': t.onPrimary,
  };
}

// In dark mode Mantine's tints are almost black; status badges need to stay loud.
const TINTED = ['oxford', 'teal', 'clay', 'green'] as const;

// Grey and sand get solid tints: translucent ones turn faint or muddy (D-031).
function solidTints(scheme: keyof typeof badgeTints): Record<string, string> {
  const { neutral, warning } = badgeTints[scheme];
  return {
    '--mantine-color-gray-light': neutral.bg,
    '--mantine-color-gray-light-hover': neutral.bg,
    '--mantine-color-gray-light-color': neutral.fg,
    '--mantine-color-sand-light': warning.bg,
    '--mantine-color-sand-light-hover': warning.bg,
    '--mantine-color-sand-light-color': warning.fg,
  };
}

export const cssVariablesResolver: CSSVariablesResolver = (resolvedTheme) => {
  const darkTints: Record<string, string> = {};
  for (const name of TINTED) {
    const scale = resolvedTheme.colors[name];
    if (!scale) continue;
    darkTints[`--mantine-color-${name}-light`] = alpha(scale[4], 0.2);
    darkTints[`--mantine-color-${name}-light-hover`] = alpha(scale[4], 0.28);
    darkTints[`--mantine-color-${name}-light-color`] = scale[2];
  }

  return {
    variables: {},
    light: {
      ...schemeVariables(tokens.light),
      ...solidTints('light'),
      '--mantine-color-error': clay[6],
    },
    dark: {
      ...schemeVariables(tokens.dark),
      ...darkTints,
      ...solidTints('dark'),
      '--mantine-color-error': clay[3],
    },
  };
};
