import { AppShell, Burger, Drawer, Title, Tooltip, VisuallyHidden } from '@mantine/core';
import { useDisclosure, useMediaQuery } from '@mantine/hooks';
import { IconFileText, IconHome, IconSettings, IconUsers } from '@tabler/icons-react';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import classes from '@/app/AppShellLayout.module.css';
import { ColorSchemeToggle } from '@/shared/ColorSchemeToggle';
import { LanguageToggle } from '@/shared/LanguageToggle';

// D-020: below this width the rail becomes a drawer.
const MOBILE_BREAKPOINT = 700;
const RAIL_WIDTH = 248;
// D-032: up to 1100px the rail shows icons only, so the register table still fits.
const ICON_RAIL_WIDTH = 64;
const FULL_RAIL_QUERY = '(min-width: 1100.02px)';

const NAV_ITEMS = ['home', 'reports', 'customers', 'settings'] as const;
export type NavItem = (typeof NAV_ITEMS)[number];

const NAV_ICONS = {
  home: IconHome,
  reports: IconFileText,
  customers: IconUsers,
  settings: IconSettings,
};

interface RailProps {
  active: NavItem;
  compact?: boolean;
  onNavigate?: () => void;
}

function Rail({ active, compact = false, onNavigate }: RailProps) {
  const { t } = useTranslation();

  return (
    <nav className={classes.rail} data-compact={compact || undefined} aria-label={t('nav.label')}>
      <div className={classes.brand}>{compact ? 'MKCL' : t('app.name')}</div>
      {NAV_ITEMS.map((item) => {
        const current = item === active ? 'page' : undefined;
        const label = t(`nav.${item}`);
        const Icon = NAV_ICONS[item];
        const content = compact ? (
          <>
            <Icon size={22} stroke={1.8} aria-hidden="true" />
            <VisuallyHidden>{label}</VisuallyHidden>
          </>
        ) : (
          label
        );
        return (
          <Tooltip
            key={item}
            label={label}
            disabled={!compact}
            // Mantine mirrors this in RTL: always towards the content.
            position="right"
            events={{ hover: true, focus: true, touch: true }}
          >
            {/* Only Home has a screen so far; the other items are placeholders. */}
            {item === 'home' ? (
              <Link to="/" className={classes.item} aria-current={current} onClick={onNavigate}>
                {content}
              </Link>
            ) : (
              <span className={classes.item} aria-current={current}>
                {content}
              </span>
            )}
          </Tooltip>
        );
      })}
    </nav>
  );
}

interface AppShellLayoutProps {
  title: string;
  active: NavItem;
  children: ReactNode;
}

export function AppShellLayout({ title, active, children }: AppShellLayoutProps) {
  const { t } = useTranslation();
  const [opened, { toggle, close }] = useDisclosure(false);
  // Read on the first render, so the rail does not change width after load.
  const wide = useMediaQuery(FULL_RAIL_QUERY, undefined, { getInitialValueInEffect: false });

  return (
    <AppShell
      layout="alt"
      header={{ height: 56 }}
      navbar={{
        width: wide ? RAIL_WIDTH : ICON_RAIL_WIDTH,
        breakpoint: MOBILE_BREAKPOINT,
        collapsed: { mobile: true },
      }}
      padding={wide ? 'lg' : 'sm'}
    >
      <AppShell.Header>
        <div className={classes.header}>
          <Burger
            opened={opened}
            onClick={toggle}
            className={classes.burger}
            size="sm"
            w={44}
            h={44}
            aria-label={t('nav.open')}
            aria-expanded={opened}
          />
          <Title order={1} className={classes.title}>
            {title}
          </Title>
          <LanguageToggle />
          <ColorSchemeToggle />
        </div>
      </AppShell.Header>

      <AppShell.Navbar className={classes.navbar} withBorder={false}>
        <Rail active={active} compact={!wide} />
      </AppShell.Navbar>

      <Drawer
        opened={opened}
        onClose={close}
        // Mantine mirrors this in RTL, so it always opens from the inline-start edge like the rail.
        position="left"
        size={RAIL_WIDTH}
        padding={0}
        withCloseButton={false}
        aria-label={t('nav.label')}
        styles={{ body: { height: '100%' } }}
      >
        <Rail active={active} onNavigate={close} />
      </Drawer>

      <AppShell.Main className={classes.main}>{children}</AppShell.Main>
    </AppShell>
  );
}
