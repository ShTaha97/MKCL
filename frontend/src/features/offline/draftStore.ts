// Drafts and photos kept on the device while a field screen is offline (D-022, D-125).
// IndexedDB through idb-keyval. Field screens (P6 driller, P8 receipt visit) save as the
// person types; a draft is deleted once the server has accepted its submission.
import { createStore, del, entries, get, set, type UseStore } from 'idb-keyval';

const DATABASE = 'mkcl-offline';

export interface Draft<T = unknown> {
  key: string;
  data: T;
  /** Milliseconds since the epoch. */
  savedAt: number;
}

const stores = new Map<string, UseStore>();

/** One object store per database, opened on first use (idb-keyval allows one per db). */
export function store(name: 'drafts' | 'photos' | 'queue'): UseStore {
  let found = stores.get(name);
  if (!found) {
    found = createStore(`${DATABASE}-${name}`, name);
    stores.set(name, found);
  }
  return found;
}

/** Forgets the opened stores (tests start each case from a fresh IndexedDB). */
export function resetStores(): void {
  stores.clear();
}

export async function saveDraft<T>(key: string, data: T): Promise<Draft<T>> {
  const draft: Draft<T> = { key, data, savedAt: Date.now() };
  await set(key, draft, store('drafts'));
  return draft;
}

export async function loadDraft<T>(key: string): Promise<Draft<T> | undefined> {
  return get<Draft<T>>(key, store('drafts'));
}

export async function listDrafts(): Promise<Draft[]> {
  const all = await entries<string, Draft>(store('drafts'));
  return all.map(([, draft]) => draft).sort((a, b) => a.savedAt - b.savedAt);
}

/** Removes the draft and its photos. */
export async function deleteDraft(key: string): Promise<void> {
  await del(key, store('drafts'));
  const photos = await entries<string, Blob>(store('photos'));
  await Promise.all(
    photos
      .filter(([photoKey]) => photoKey.startsWith(`${key}::`))
      .map(([photoKey]) => del(photoKey, store('photos'))),
  );
}

/** A photo for one slot of a draft (e.g. the 4 mandatory site photos). */
export async function savePhoto(draftKey: string, slot: string, photo: Blob): Promise<void> {
  await set(`${draftKey}::${slot}`, photo, store('photos'));
}

export async function loadPhotos(draftKey: string): Promise<Record<string, Blob>> {
  const photos = await entries<string, Blob>(store('photos'));
  const prefix = `${draftKey}::`;
  return Object.fromEntries(
    photos
      .filter(([photoKey]) => photoKey.startsWith(prefix))
      .map(([photoKey, blob]) => [photoKey.slice(prefix.length), blob]),
  );
}
