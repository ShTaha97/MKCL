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

/** Where to go after signing in. */
export function landingPath(user: CurrentUser): string {
  if (user.must_change_password) return '/password';
  return needsSectionChoice(user) ? '/choose' : '/';
}
