// Where a person lands after choosing a section (D-068): the deep link they opened, when
// the chosen section allows it.
import { describe, expect, it } from 'vitest';

import { afterChoosing, sectionOfPath } from '@/features/auth/section';

describe('sectionOfPath', () => {
  it('knows each section’s own screens and the shared ones', () => {
    expect(sectionOfPath('/barcode/reports')).toBe('barcode');
    expect(sectionOfPath('/lab/tasks')).toBe('lab');
    expect(sectionOfPath('/soil/projects/5')).toBe('lab');
    expect(sectionOfPath('/master/customers')).toBeNull();
    expect(sectionOfPath('/admin/users')).toBeNull();
    expect(sectionOfPath('/')).toBeNull();
    expect(sectionOfPath('/barcodes')).toBeNull();
  });
});

describe('afterChoosing', () => {
  it('returns to a shared screen in either section, keeping its query', () => {
    expect(afterChoosing('lab', '/master/customers?q=1#top')).toBe('/master/customers?q=1#top');
    expect(afterChoosing('barcode', '/master/customers')).toBe('/master/customers');
  });

  it('returns to a section screen only in that section', () => {
    expect(afterChoosing('lab', '/soil/projects')).toBe('/soil/projects');
    expect(afterChoosing('barcode', '/soil/projects')).toBe('/');
    expect(afterChoosing('barcode', '/barcode/reports/7')).toBe('/barcode/reports/7');
    expect(afterChoosing('lab', '/barcode/reports/7')).toBe('/');
  });

  it('goes home without a link, or with one that is not a page of this app', () => {
    expect(afterChoosing('lab', undefined)).toBe('/');
    expect(afterChoosing('lab', 42)).toBe('/');
    expect(afterChoosing('lab', 'https://example.com/')).toBe('/');
    expect(afterChoosing('lab', '//example.com/x')).toBe('/');
    expect(afterChoosing('lab', '/choose')).toBe('/');
    expect(afterChoosing('lab', '/login')).toBe('/');
  });
});
