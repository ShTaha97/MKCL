// Where a person lands after choosing a section (D-068): the deep link they opened, when
// the chosen section allows it.
import { describe, expect, it } from 'vitest';

import { afterChoosing, landingPath, sectionOfPath, wantedPath } from '@/features/auth/section';
import { user } from '@/test/fakeApi';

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

describe('landingPath (D-140 #2)', () => {
  it('returns to the link opened while signed out, when safe and allowed', () => {
    const lab = user({ permissions: ['lab.access'] });
    expect(landingPath(lab, '/soil/projects/5')).toBe('/soil/projects/5');
    expect(landingPath(lab, '/barcode/reports')).toBe('/');
    expect(landingPath(lab, '//evil.example/x')).toBe('/');
    expect(landingPath(lab, '/\\evil.example')).toBe('/');
    expect(landingPath(lab, '/soil\nprojects')).toBe('/');
    expect(landingPath(lab, '/password')).toBe('/');
    expect(landingPath(lab)).toBe('/');
    // Without any section, only the shared screens.
    expect(landingPath(user(), '/master/customers')).toBe('/master/customers');
    expect(landingPath(user(), '/soil/projects')).toBe('/');
  });

  it('asks for the password change or the section first', () => {
    expect(landingPath(user({ must_change_password: true }), '/soil/projects')).toBe('/password');
    sessionStorage.clear();
    expect(landingPath(user({ permissions: ['lab.access', 'barcode.access'] }), '/x')).toBe(
      '/choose',
    );
  });

  it('reads the link from the router state only when it is there', () => {
    expect(wantedPath({ from: '/a' })).toBe('/a');
    expect(wantedPath(null)).toBeUndefined();
    expect(wantedPath('x')).toBeUndefined();
  });
});
