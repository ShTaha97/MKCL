import { screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it } from 'vitest';

import i18n, { setLanguage } from '@/i18n';
import { DesignPage } from '@/pages/DesignPage';
import ar from '@/pages/design-locales/ar.json';
import en from '@/pages/design-locales/en.json';
import { renderApp } from '@/test/render';
import { contrastRatio } from '@/theme/contrast';

function keys(value: object, prefix = ''): string[] {
  return Object.entries(value).flatMap(([key, child]) =>
    typeof child === 'object' ? keys(child as object, `${prefix}${key}.`) : [`${prefix}${key}`],
  );
}

function renderPage() {
  renderApp(
    <MemoryRouter>
      <DesignPage />
    </MemoryRouter>,
  );
}

afterEach(async () => {
  window.history.replaceState(null, '', '/');
  await setLanguage('ar');
  localStorage.clear();
});

describe('DesignPage', () => {
  it('has the same showcase keys in Arabic and English', () => {
    expect(keys(en).sort()).toEqual(keys(ar).sort());
  });

  it('computes contrast ratios', () => {
    expect(contrastRatio('#000000', '#ffffff')).toBeCloseTo(21);
  });

  it('lists eight sample reports', () => {
    renderPage();

    expect(screen.getAllByText(/^MGQO-0\d{4}$/)).toHaveLength(8);
  });

  it('takes language and colour scheme from the URL', async () => {
    window.history.replaceState(null, '', '/design?lang=en&scheme=dark');

    renderPage();

    expect(await screen.findByRole('heading', { name: 'Design system' })).toBeInTheDocument();
    expect(i18n.language).toBe('en');
    expect(document.documentElement.getAttribute('data-mantine-color-scheme')).toBe('dark');
  });
});
