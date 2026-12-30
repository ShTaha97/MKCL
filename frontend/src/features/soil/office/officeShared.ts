// Helpers shared by the soil office screens (Phase 7: description → issued report).
import type { KindEnum } from '@/api/generated/model';

import { toNumber } from '../shared';

export const FINAL_PATH = '/soil/final';

export function logSheetPath(id: number): string {
  return `/soil/projects/${String(id)}/log-sheet`;
}

/** A report version's original, or its stamped copy. */
export function versionUrl(project: number, version: number, stamped = false): string {
  const base = `/api/v1/soil/projects/${String(project)}/report/versions/${String(version)}/`;
  return stamped ? `${base}?stamped=1` : base;
}

export function workingFileUrl(project: number, file: number): string {
  return `/api/v1/soil/projects/${String(project)}/report/working-files/${String(file)}/`;
}

export function workbookUrl(set: number, footing: number): string {
  return `/api/v1/settlement/sets/${String(set)}/footings/${String(footing)}/workbook/`;
}

export function setFileUrl(set: number, file: number): string {
  return `/api/v1/settlement/sets/${String(set)}/files/${String(file)}/`;
}

/** What a layer's type makes it (the server's `field.kind_of`, mirrored for live markers). */
export type LayerKind = 'none' | 'other' | 'fill' | 'rock' | 'soil';

const ROCK =
  /بازلت|جرانيت|صخر|basalt|granite|rock|andesite|rhyolite|limestone|sandstone|diorite|scoria|tuff/i;

export function kindOf(soilType: string): LayerKind {
  const text = soilType.trim();
  if (text === '') return 'none';
  if (/\(Other\)\s*$|^أخرى/.test(text)) return 'other';
  if (/ردم|\bfill\b/i.test(text)) return 'fill';
  if (ROCK.test(text)) return 'rock';
  return 'soil';
}

export interface LayerValues {
  soil_type: string;
  colour: string;
  moisture: string;
  density: string;
  weathering: string;
  fracturing: string;
}

/** The fields a layer still needs before the log can be approved (old descMissing). */
export function layerGaps(layer: LayerValues): (keyof LayerValues)[] {
  const kind = kindOf(layer.soil_type);
  if (kind === 'fill') return [];
  if (kind === 'none' || kind === 'other') return ['soil_type'];
  const gaps: (keyof LayerValues)[] = [];
  if (!layer.colour.trim()) gaps.push('colour');
  if (kind === 'soil') {
    if (!layer.density.trim()) gaps.push('density');
    if (!layer.moisture.trim()) gaps.push('moisture');
  } else {
    if (!layer.weathering.trim()) gaps.push('weathering');
    if (!layer.fracturing.trim()) gaps.push('fracturing');
  }
  return gaps;
}

function round2(value: number): number {
  return Math.round(value * 100) / 100;
}

/** Excavation = D + fill/100 + gravel/100 (old approveLog), or null until D is a number. */
export function excavationOf(depth: string, fillCm: string, gravelCm: string): number | null {
  const d = toNumber(depth);
  if (d === null) return null;
  return round2(d + (toNumber(fillCm) ?? 0) / 100 + (toNumber(gravelCm) ?? 0) / 100);
}

/** Water below founding = max(0, water − D); null without both numbers. */
export function waterBelowOf(water: string, depth: string): number | null {
  const w = toNumber(water);
  const d = toNumber(depth);
  if (w === null || d === null) return null;
  return round2(Math.max(0, w - d));
}

/** The upload kind of a working file: PDF, image or Excel (D-141 #4). */
export function fileKind(file: File): KindEnum | null {
  const name = file.name.toLowerCase();
  if (file.type === 'application/pdf' || name.endsWith('.pdf')) return 'pdf';
  if (file.type.startsWith('image/')) return 'image';
  if (name.endsWith('.xlsx')) return 'xlsx';
  return null;
}

/** A plain number as the API's decimal string, or null when empty. */
export function decimal(text: string): string | null {
  const value = toNumber(text);
  return value === null ? null : String(value);
}

/** Arabic letters anywhere: the workbook header must be English. */
export function hasArabic(text: string): boolean {
  return /[\u0600-\u06ff]/.test(text);
}
