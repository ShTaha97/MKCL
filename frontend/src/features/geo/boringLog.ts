// The boring log editor's data (old `blogNew` / `blogRow`) and the TEST BORING LOG layout
// (old `blogPreview`): rows by depth, 74 px per metre, the N-value curve, strata hatching.
import { num } from './uscs';

export const HEADER_FIELDS = [
  'boring',
  'elev',
  'datum',
  'location',
  'driller',
  'logger',
  'rig',
  'bdate',
  'wd1',
  'wd2',
  'notes',
] as const;
export const PROJECT_FIELDS = ['project', 'projnum', 'client', 'east', 'north', 'station'] as const;
export const LAYER_FIELDS = [
  'depth',
  'uscs',
  'desc',
  'snum',
  'stype',
  'slen',
  'blows',
  'nval',
  'nm',
  'll',
  'pi',
] as const;

export type HeaderField = (typeof HEADER_FIELDS)[number];
export type ProjectField = (typeof PROJECT_FIELDS)[number];
export type LayerField = (typeof LAYER_FIELDS)[number];

export type Header = Record<HeaderField, string> & { reject: '' | 'Y' | 'N' };
export type ProjectInfo = Record<ProjectField, string>;
export type Layer = Record<LayerField, string> & { key: string };

export interface Boring {
  key: string;
  h: Header;
  p: ProjectInfo;
  layers: Layer[];
}

export const USCS_OPTIONS = [
  'GW',
  'GP',
  'GM',
  'GC',
  'GC-GM',
  'GW-GM',
  'GP-GC',
  'SW',
  'SP',
  'SM',
  'SC',
  'SC-SM',
  'SW-SM',
  'SP-SC',
  'ML',
  'CL',
  'CL-ML',
  'OL',
  'MH',
  'CH',
  'OH',
  'PT',
  'ROCK',
  'FILL',
] as const;
export const SAMPLE_TYPES = ['P', 'S', 'R', 'U', 'C', 'B', 'G'] as const;

let counter = 0;
/** A key for React lists; unique within the page's life. */
export function newKey(): string {
  counter += 1;
  return `${Date.now().toString(36)}-${String(counter)}`;
}

function blank<K extends string>(fields: readonly K[]): Record<K, string> {
  return Object.fromEntries(fields.map((field) => [field, ''])) as Record<K, string>;
}

export function newLayer(values: Partial<Record<LayerField, string>> = {}): Layer {
  return { ...blank(LAYER_FIELDS), ...values, key: newKey() };
}

/** A new boring `B-<n>` with one empty layer. */
export function newBoring(n: number): Boring {
  return {
    key: newKey(),
    h: { ...blank(HEADER_FIELDS), boring: `B-${String(n)}`, reject: '' },
    p: blank(PROJECT_FIELDS),
    layers: [newLayer()],
  };
}

export type StrataKind = 'clay' | 'silt' | 'sand' | 'gravel' | 'rock' | 'fill' | 'peat' | 'other';

/** The hatching a USCS symbol draws in the SOIL SYMB. column. */
export function strataKind(uscs: string): StrataKind {
  const u = uscs.toUpperCase().trim();
  if (/^(CL|CH|OL|OH)/.test(u)) return 'clay';
  if (/^(ML|MH)/.test(u)) return 'silt';
  if (/^(SW|SP|SM|SC)/.test(u)) return 'sand';
  if (/^(GW|GP|GM|GC)/.test(u)) return 'gravel';
  if (/ROCK|BASALT|GRANITE|LIMESTONE|^R$/.test(u)) return 'rock';
  if (/FILL/.test(u)) return 'fill';
  if (/^PT|PEAT/.test(u)) return 'peat';
  return 'other';
}

export const PX_PER_M = 74;
export const MIN_ROW = 44;
export const CURVE_WIDTH = 168;
export const N_MAX = 60;
export const CURVE_GRID = [10, 30, 50] as const;

/** Where N sits on the curve, clamped to 0–60. */
export function curveX(n: number): number {
  return Math.max(0, Math.min(1, n / N_MAX)) * CURVE_WIDTH;
}

export interface LogRow {
  layer: Layer;
  top: number;
  bottom: number;
  /** The last row also prints its bottom depth. */
  last: boolean;
  height: number;
  n: number | null;
}

/** The printed rows: layers with a depth, a symbol or a description, by depth; a layer ends
 * at the next one's depth, the last 1.2 m below its top. */
export function logRows(layers: readonly Layer[]): LogRow[] {
  const used = layers
    .filter((layer) => layer.depth !== '' || layer.uscs !== '' || layer.desc !== '')
    .map((layer) => ({ layer, top: num(layer.depth) ?? 0 }))
    .sort((a, b) => a.top - b.top);
  return used.map(({ layer, top }, index) => {
    const next = used[index + 1];
    const bottom = next ? next.top : top + 1.2;
    const n = num(layer.nval);
    return {
      layer,
      top,
      bottom,
      last: !next,
      height: Math.max(MIN_ROW, (bottom - top) * PX_PER_M),
      n: n !== null && Number.isFinite(n) ? n : null,
    };
  });
}

/** A depth as the sheet prints it: no trailing zeros. */
export function depthText(value: number): string {
  return String(Number(value.toFixed(2)));
}
