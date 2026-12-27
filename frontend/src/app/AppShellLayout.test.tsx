// D-032: the icon rail must keep every item's name.
import { screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it } from 'vitest';

import { AppShellLayout } from '@/app/AppShellLayout';
import { renderApp } from '@/test/render';

const original = window.matchMedia.bind(window);

afterEach(() => {
  window.matchMedia = original;
});

function renderShell(wide: boolean) {
  window.matchMedia = (query: string) => {
    const list = original(query);
    Object.defineProperty(list, 'matches', { value: wide });
    return list;
  };
  renderApp(
    <MemoryRouter>
      <AppShellLayout title="t" active="home">
        content
      </AppShellLayout>
    </MemoryRouter>,
  );
  return screen.getByRole('navigation', { name: 'القائمة الرئيسية' });
}

describe('AppShellLayout rail', () => {
  it.each([true, false])('names every item (wide: %s)', (wide) => {
    const rail = renderShell(wide);

    expect(within(rail).getByRole('link', { name: 'الرئيسية' })).toHaveAttribute(
      'aria-current',
      'page',
    );
    for (const name of ['التقارير', 'العملاء', 'الإعدادات']) {
      expect(within(rail).getByText(name)).toBeInTheDocument();
    }
    expect(rail.querySelectorAll('svg')).toHaveLength(wide ? 0 : 4);
  });
});
