// P0-T06 acceptance tests for light/dark switching (written first, by Opus).
import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { ColorSchemeToggle } from '@/shared/ColorSchemeToggle';
import { renderApp } from '@/test/render';

describe('ColorSchemeToggle', () => {
  it('switches between light and dark and labels the next action', async () => {
    const user = userEvent.setup();
    renderApp(<ColorSchemeToggle />);

    const root = document.documentElement;
    expect(root.getAttribute('data-mantine-color-scheme')).toBe('light');

    await user.click(screen.getByRole('button', { name: 'الوضع الداكن' }));
    expect(root.getAttribute('data-mantine-color-scheme')).toBe('dark');

    await user.click(screen.getByRole('button', { name: 'الوضع الفاتح' }));
    expect(root.getAttribute('data-mantine-color-scheme')).toBe('light');
  });
});
