// The visit form's draft as kept on the device, what it still lacks and the API body.
import type { BottomEnum, ReceiptPhoto, StreetEnum } from '@/api/generated/model';

import { DIRECTIONS, PHOTO_SLOTS, toNumber } from '../shared';
import type { PendingPhoto } from './visitQueue';

export interface VisitDraft {
  readings: Record<(typeof DIRECTIONS)[number], string>;
  pit_level: string;
  street: StreetEnum | '';
  bottom: BottomEnum | '';
  note: string;
}

export const EMPTY_VISIT: VisitDraft = {
  readings: { N: '', S: '', E: '', W: '' },
  pit_level: '',
  street: '',
  bottom: '',
  note: '',
};

export type VisitProblem = 'readings' | 'pitLevel' | 'street' | 'bottom' | 'photos';

/** What the device can already tell is missing (the server checks again). */
export function visitProblems(draft: VisitDraft, repl: boolean, photos: number): VisitProblem[] {
  const problems: VisitProblem[] = [];
  const values = DIRECTIONS.map((side) => toNumber(draft.readings[side]));
  if (values.some((value) => value === null || (repl ? value < 0 : value <= 0))) {
    problems.push('readings');
  }
  const pit = toNumber(draft.pit_level);
  if (repl && (pit === null || pit <= 0)) problems.push('pitLevel');
  if (!draft.street) problems.push('street');
  if (!draft.bottom) problems.push('bottom');
  if (photos < PHOTO_SLOTS.length) problems.push('photos');
  return problems;
}

/** The API's visit body from the draft. */
export function visitRequest(draft: VisitDraft, repl: boolean) {
  const number = (text: string) => String(toNumber(text) ?? '');
  return {
    readings: Object.fromEntries(
      DIRECTIONS.map((side) => [side, number(draft.readings[side])]),
    ) as VisitDraft['readings'],
    pit_level: repl ? number(draft.pit_level) : null,
    street: draft.street,
    bottom: draft.bottom,
    note: draft.note.trim(),
  };
}

/** How many slots hold a photo, on the server or waiting on the device. */
export function takenCount(photos: readonly ReceiptPhoto[], pending: PendingPhoto[]): number {
  return PHOTO_SLOTS.filter(
    (slot) =>
      photos.some((photo) => photo.slot === slot) ||
      pending.some((item) => item.slot === slot && !item.refused),
  ).length;
}
