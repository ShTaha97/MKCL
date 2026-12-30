// The driller's log as typed on the device (D-125): every value a string while editing,
// turned into the API's shape when it is sent.
import type {
  SoilBorehole,
  SoilBoreholeRequest,
  SoilLayerRequest,
  SoilLog,
  SoilSptRequest,
} from '@/api/generated/model';

import type { MissingItem } from '../shared';
import { toNumber } from '../shared';

export const LAYER_FIELDS = [
  'depth_from',
  'depth_to',
  'soil_type',
  'colour',
  'moisture',
  'boulders',
  'boulders_percent',
  'rqd',
  'core_recovery',
  'note',
] as const;
export type LayerDraft = Record<(typeof LAYER_FIELDS)[number], string>;

export const SPT_FIELDS = [
  'depth_from',
  'depth_to',
  'n1',
  'n2',
  'n3',
  'skip',
  'skip_blows',
  'skip_cm',
  'skip_text',
] as const;
export type SptDraft = Record<(typeof SPT_FIELDS)[number], string>;

export interface BoreholeDraft {
  name: string;
  lat: string;
  lng: string;
  gps_accuracy: string;
  gps_source: string;
  outside_reason: string;
  water_depth: string;
  water_reference: string;
  water_remeasure: boolean;
  ground_level: string;
  layers: LayerDraft[];
  spt: SptDraft[];
}

export interface LogDraft {
  ground_level: string;
  notes: string;
  boreholes: BoreholeDraft[];
  /** Changed on the device since it was last queued. */
  dirty: boolean;
}

export function draftKey(log: number): string {
  return `soil-log:${String(log)}`;
}

const text = (value: unknown): string =>
  typeof value === 'string'
    ? value
    : typeof value === 'number' || typeof value === 'boolean'
      ? String(value)
      : '';

export function emptyLayer(from = ''): LayerDraft {
  return Object.fromEntries(
    LAYER_FIELDS.map((name) => [name, name === 'depth_from' ? from : '']),
  ) as LayerDraft;
}

export function emptySpt(from = ''): SptDraft {
  return Object.fromEntries(
    SPT_FIELDS.map((name) => [name, name === 'depth_from' ? from : '']),
  ) as SptDraft;
}

export function emptyBorehole(name: string): BoreholeDraft {
  return {
    name,
    lat: '',
    lng: '',
    gps_accuracy: '',
    gps_source: '',
    outside_reason: '',
    water_depth: '',
    water_reference: '',
    water_remeasure: false,
    ground_level: '',
    layers: [emptyLayer('0')],
    spt: [],
  };
}

function boreholeDraft(hole: SoilBorehole): BoreholeDraft {
  return {
    name: hole.name,
    lat: text(hole.lat),
    lng: text(hole.lng),
    gps_accuracy: text(hole.gps_accuracy),
    gps_source: text(hole.gps_source),
    outside_reason: text(hole.outside_reason),
    water_depth: text(hole.water_depth),
    water_reference: text(hole.water_reference),
    water_remeasure: hole.water_remeasure ?? false,
    ground_level: text(hole.ground_level),
    layers: (hole.layers ?? []).map(
      (layer) =>
        Object.fromEntries(LAYER_FIELDS.map((name) => [name, text(layer[name])])) as LayerDraft,
    ),
    spt: (hole.spt ?? []).map(
      (reading) =>
        Object.fromEntries(SPT_FIELDS.map((name) => [name, text(reading[name])])) as SptDraft,
    ),
  };
}

export function fromLog(log: SoilLog): LogDraft {
  return {
    ground_level: log.ground_level ?? '',
    notes: log.notes ?? '',
    boreholes: log.boreholes.map(boreholeDraft),
    dirty: false,
  };
}

/** A decimal as the API takes it: a plain string, or null when empty. */
function decimal(value: string): string | null {
  const number = toNumber(value);
  return number === null ? null : String(number);
}

function whole(value: string): number | null {
  const number = toNumber(value);
  return number === null ? null : Math.round(number);
}

function layerRequest(layer: LayerDraft): SoilLayerRequest {
  return {
    depth_from: decimal(layer.depth_from) ?? '0',
    depth_to: decimal(layer.depth_to),
    soil_type: layer.soil_type.trim(),
    colour: layer.colour.trim(),
    moisture: layer.moisture.trim(),
    boulders: layer.boulders.trim(),
    boulders_percent: decimal(layer.boulders_percent),
    note: layer.note.trim(),
    rqd: layer.rqd.trim(),
    core_recovery: layer.core_recovery.trim(),
  };
}

function sptRequest(reading: SptDraft): SoilSptRequest {
  return {
    depth_from: decimal(reading.depth_from) ?? '0',
    depth_to: decimal(reading.depth_to),
    n1: whole(reading.n1),
    n2: whole(reading.n2),
    n3: whole(reading.n3),
    skip: reading.skip as SoilSptRequest['skip'],
    skip_blows: whole(reading.skip_blows),
    skip_cm: whole(reading.skip_cm),
    skip_text: reading.skip_text.trim(),
  };
}

export function boreholesRequest(draft: LogDraft): { boreholes: SoilBoreholeRequest[] } {
  return {
    boreholes: draft.boreholes.map((hole) => ({
      name: hole.name.trim(),
      lat: decimal(hole.lat),
      lng: decimal(hole.lng),
      gps_accuracy: decimal(hole.gps_accuracy),
      gps_source: hole.gps_source,
      outside_reason: hole.outside_reason.trim(),
      water_depth: hole.water_depth.trim(),
      water_reference: hole.water_reference.trim(),
      water_remeasure: hole.water_remeasure,
      ground_level: hole.ground_level.trim(),
      layers: hole.layers.map(layerRequest),
      spt: hole.spt.map(sptRequest),
    })),
  };
}

/** N = N2 + N3 (spec 20 §5B.1), shown as the driller types. */
export function nValue(reading: SptDraft): number | null {
  const n2 = whole(reading.n2);
  const n3 = whole(reading.n3);
  return n2 === null || n3 === null ? null : n2 + n3;
}

export type DraftProblem = 'depthRequired' | 'notNumber' | 'nameRequired' | 'nameTwice';

/** What the device can check before sending; the server checks the rest. */
export function draftProblems(draft: LogDraft): { borehole: string; problem: DraftProblem }[] {
  const found: { borehole: string; problem: DraftProblem }[] = [];
  const names = draft.boreholes.map((hole) => hole.name.trim());
  draft.boreholes.forEach((hole, index) => {
    const name = names[index] ?? '';
    if (!name) found.push({ borehole: hole.name, problem: 'nameRequired' });
    else if (names.indexOf(name) !== index) found.push({ borehole: name, problem: 'nameTwice' });
    const rows = [...hole.layers, ...hole.spt];
    if (rows.some((row) => row.depth_from.trim() === '')) {
      found.push({ borehole: name, problem: 'depthRequired' });
    }
    const numbers = [
      hole.lat,
      hole.lng,
      ...hole.layers.flatMap((layer) => [layer.depth_from, layer.depth_to, layer.boulders_percent]),
      ...hole.spt.flatMap((reading) => [
        reading.depth_from,
        reading.depth_to,
        reading.n1,
        reading.n2,
        reading.n3,
        reading.skip_blows,
        reading.skip_cm,
      ]),
    ];
    if (numbers.some((value) => value.trim() !== '' && toNumber(value) === null)) {
      found.push({ borehole: name, problem: 'notNumber' });
    }
  });
  return found;
}

/** The submission gate's refusal, `{fields: {B1: [{code, message}], site: [...]}}`, as items. */
export function gateItems(body: unknown): MissingItem[] {
  if (typeof body !== 'object' || body === null) return [];
  const { fields } = body as { fields?: unknown };
  if (typeof fields !== 'object' || fields === null) return [];
  return Object.entries(fields as Record<string, unknown>).flatMap(([group, list]) =>
    Array.isArray(list)
      ? list.map((item: unknown) => {
          const record = (typeof item === 'object' && item !== null ? item : {}) as Record<
            string,
            unknown
          >;
          return {
            code: text(record.code),
            text: text(record.message),
            borehole: group === 'site' ? '' : group,
          };
        })
      : [],
  );
}

/** Items grouped: the site first, then each borehole in order. */
export function byBorehole(items: readonly MissingItem[]): [string, MissingItem[]][] {
  const groups = new Map<string, MissingItem[]>();
  for (const item of items) {
    const list = groups.get(item.borehole) ?? [];
    list.push(item);
    groups.set(item.borehole, list);
  }
  return [...groups.entries()].sort(([a], [b]) =>
    a === '' ? -1 : b === '' ? 1 : a.localeCompare(b, 'en', { numeric: true }),
  );
}
