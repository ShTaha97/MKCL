// The section a person works in (D-068), remembered for the browser session.
import type { CurrentUser } from '@/api/generated/model';

export const SECTION_STORAGE_KEY = 'mkcl.section';

export const SECTIONS = ['barcode', 'lab'] as const;
export type Section = (typeof SECTIONS)[number];

const SECTION_PERMISSIONS: Record<Section, string> = {
  barcode: 'barcode.access',
  lab: 'lab.access',
};

export function allowedSections(user: CurrentUser): Section[] {
  return SECTIONS.filter((section) => user.permissions.includes(SECTION_PERMISSIONS[section]));
}

/** The remembered section if still allowed, else the only one, else none. */
export function currentSection(user: CurrentUser): Section | null {
  const allowed = allowedSections(user);
  const stored = sessionStorage.getItem(SECTION_STORAGE_KEY);
  const remembered = allowed.find((section) => section === stored);
  if (remembered) return remembered;
  return allowed.length === 1 ? (allowed[0] ?? null) : null;
}

export function needsSectionChoice(user: CurrentUser): boolean {
  return allowedSections(user).length > 1 && currentSection(user) === null;
}

export function storeSection(section: Section): void {
  sessionStorage.setItem(SECTION_STORAGE_KEY, section);
}

export function clearSection(): void {
  sessionStorage.removeItem(SECTION_STORAGE_KEY);
}

/** The section a screen belongs to; null for the shared ones (home, master data, admin). */
export function sectionOfPath(path: string): Section | null {
  const top = path.split('/')[1] ?? '';
  if (top === 'barcode') return 'barcode';
  if (top === 'lab' || top === 'soil') return 'lab';
  return null;
}

function hasControl(text: string): boolean {
  for (let index = 0; index < text.length; index += 1) {
    if (text.charCodeAt(index) < 0x20) return true;
  }
  return false;
}

/** Where to go once a section is chosen: the link first asked for, when that section
 * allows it, else the section's home. Only this app's own paths are followed: never
 * another site, `//host`, or a backslash the browser would read as one. With no section,
 * only the shared screens. */
export function afterChoosing(section: Section | null, wanted: unknown): string {
  if (
    typeof wanted !== 'string' ||
    !wanted.startsWith('/') ||
    wanted.startsWith('//') ||
    wanted.includes('\\') ||
    hasControl(wanted)
  ) {
    return '/';
  }
  const path = wanted.split(/[?#]/)[0] ?? '';
  if (['/choose', '/login', '/password'].includes(path.replace(/(?<=.)\/+$/, ''))) return '/';
  const owner = sectionOfPath(path);
  return owner === null || owner === section ? wanted : '/';
}

/** Where to go after signing in: the password change or the section choice first, then
 * the link asked for while signed out (D-140 #2), when this person's section allows it. */
export function landingPath(user: CurrentUser, wanted?: unknown): string {
  if (user.must_change_password) return '/password';
  if (needsSectionChoice(user)) return '/choose';
  return afterChoosing(currentSection(user), wanted);
}

/** The link a signed-out person opened, kept in the router state through the sign-in. */
export function wantedPath(state: unknown): unknown {
  return typeof state === 'object' && state !== null && 'from' in state ? state.from : undefined;
}
