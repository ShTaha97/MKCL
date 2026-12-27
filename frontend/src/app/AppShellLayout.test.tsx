// D-032: the icon rail must keep every item's name.
// P1-T09: the items now come from the signed-in user's permissions.
import { screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { FakeApi, goto, user } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

const original = window.matchMedia.bind(window);

beforeEach(() => {
  const api = new FakeApi();
  api.signedIn(user({ permissions: ['barcode.access', 'admin.audit.view'] }));
  api.install();
  sessionStorage.clear();
  goto('/');
});

afterEach(() => {
  window.matchMedia = original;
  vi.unstubAllGlobals();
});

async function renderShell(wide: boolean) {
  window.matchMedia = (query: string) => {
    const list = original(query);
    Object.defineProperty(list, 'matches', { value: wide });
    return list;
  };
  renderApp(<App />);
  return screen.findByRole('navigation', { name: 'القائمة الرئيسية' });
}

describe('AppShellLayout rail', () => {
  it.each([true, false])('names every item (wide: %s)', async (wide) => {
    const rail = await renderShell(wide);

    expect(within(rail).getByRole('link', { name: 'الرئيسية' })).toHaveAttribute(
      'aria-current',
      'page',
    );
    expect(within(rail).getByRole('link', { name: 'سجل التدقيق' })).toBeInTheDocument();
    const links = within(rail).getAllByRole('link');
    if (!wide) {
      // Icon rail: every item keeps an icon and an accessible name.
      for (const link of links) {
        expect(link.querySelector('svg')).not.toBeNull();
        expect(link).toHaveAccessibleName();
      }
    }
  });
});
