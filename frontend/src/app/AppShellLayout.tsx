import { AppShell, Burger, Drawer, Title } from '@mantine/core';
import { useDisclosure } from '@mantine/hooks';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import classes from '@/app/AppShellLayout.module.css';
import { ColorSchemeToggle } from '@/shared/ColorSchemeToggle';
import { LanguageToggle } from '@/shared/LanguageToggle';

// D-020: below this width the rail becomes a drawer.
const MOBILE_BREAKPOINT = 700;
const RAIL_WIDTH = 248;

const NAV_ITEMS = ['home', 'reports', 'customers', 'settings'] as const;
export type NavItem = (typeof NAV_ITEMS)[number];

function Rail({ active, onNavigate }: { active: NavItem; onNavigate?: () => void }) {
  const { t } = useTranslation();

  return (
    <nav className={classes.rail} aria-label={t('nav.label')}>
      <div className={classes.brand}>{t('app.name')}</div>
      {NAV_ITEMS.map((item) => {
        const current = item === active ? 'page' : undefined;
        // Only Home has a screen so far; the other items are placeholders.
        return item === 'home' ? (
          <Link
            key={item}
            to="/"
            className={classes.item}
            aria-current={current}
            onClick={onNavigate}
          >
            {t(`nav.${item}`)}
          </Link>
        ) : (
          <span key={item} className={classes.item} aria-current={current}>
            {t(`nav.${item}`)}
          </span>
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

  return (
    <AppShell
      layout="alt"
      header={{ height: 56 }}
      navbar={{ width: RAIL_WIDTH, breakpoint: MOBILE_BREAKPOINT, collapsed: { mobile: true } }}
      padding={{ base: 'sm', sm: 'lg' }}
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
        <Rail active={active} />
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
