import { AppShell, Burger, Drawer, Title, Tooltip, VisuallyHidden } from '@mantine/core';
import { useDisclosure, useMediaQuery } from '@mantine/hooks';
import {
  IconAddressBook,
  IconAdjustments,
  IconArrowsExchange,
  IconBriefcase,
  IconBuilding,
  IconCategory,
  IconChecklist,
  IconFilePlus,
  IconFileText,
  IconHistory,
  IconFlask,
  IconHome,
  IconInbox,
  IconKey,
  IconLogout,
  IconMap2,
  IconShieldLock,
  IconSparkles,
  IconUsers,
  type Icon,
} from '@tabler/icons-react';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { NavLink } from 'react-router';

import classes from '@/app/AppShellLayout.module.css';
import type { CurrentUser } from '@/api/generated/model';
import { allowedSections, currentSection } from '@/features/auth/section';
import { useCurrentUser } from '@/features/auth/session';
import { useSignOut } from '@/features/auth/useSignOut';
import { ADMIN_LAB_ROUTES, LAB_ROUTES } from '@/features/lab/shared';
import { COMPACTION_ITEMS } from '@/features/compaction/routes';
import { CONCRETE_ITEMS } from '@/features/concrete/routes';
import { GEO_ITEMS } from '@/features/geo/routes';
import { RECEIPT_ITEMS } from '@/features/receipts/routes';
import { holdsAny } from '@/features/receipts/shared';
import { SAMPLE_ITEMS } from '@/features/samples/routes';
import { SOIL_ITEMS } from '@/features/soil/routes';
import { NotificationsLink } from '@/features/notifications/NotificationsLink';
import { VERIFY_NAV_ITEM } from '@/features/verify/routes';
import { errorMessage } from '@/i18n/errors';
import { ColorSchemeToggle } from '@/shared/ColorSchemeToggle';
import { LanguageToggle } from '@/shared/LanguageToggle';

// D-020: below this width the rail becomes a drawer.
const MOBILE_BREAKPOINT = 700;
const RAIL_WIDTH = 248;
// D-032: up to 1100px the rail shows icons only, so the register table still fits.
const ICON_RAIL_WIDTH = 64;
const FULL_RAIL_QUERY = '(min-width: 1100.02px)';

// Master data, shared by both sections (D-090, D-091).
const MASTER_ITEMS = [
  { to: '/master/customers', label: 'nav.customers', icon: IconAddressBook },
  { to: '/master/projects', label: 'nav.projects', icon: IconBriefcase },
  { to: '/master/plots', label: 'nav.plots', icon: IconMap2 },
  { to: '/master/offices', label: 'nav.offices', icon: IconBuilding },
] as const;

// The barcode section's own screens (P3-T07), each by its permission.
const BARCODE_ITEMS = [
  {
    to: '/barcode/reports',
    label: 'nav.reports',
    icon: IconFileText,
    permission: 'barcode.access',
  },
  {
    to: '/barcode/reports/new',
    label: 'nav.addReport',
    icon: IconFilePlus,
    permission: 'barcode.report.create',
  },
  {
    to: '/barcode/types',
    label: 'nav.types',
    icon: IconCategory,
    permission: 'barcode.type.manage',
  },
  VERIFY_NAV_ITEM,
] as const;

// The lab section's common screens (spec §5.3 "لوحتي" and settings), each by its
// permission. Screens of later phases are added with them: no links to missing screens.
const LAB_ITEMS = [
  { to: LAB_ROUTES.tasks, label: 'nav.tasks', icon: IconChecklist, permission: 'lab.access' },
  { to: LAB_ROUTES.inbox, label: 'nav.inbox', icon: IconInbox, permission: 'lab.inbox.manage' },
  {
    to: LAB_ROUTES.settings,
    label: 'nav.labSettings',
    icon: IconAdjustments,
    permission: 'lab.settings.manage',
  },
] as const;

const ADMIN_ITEMS = [
  { to: '/admin/users', label: 'nav.users', icon: IconUsers, permission: 'admin.users.manage' },
  {
    to: '/admin/roles',
    label: 'nav.roles',
    icon: IconShieldLock,
    permission: 'admin.roles.manage',
  },
  { to: '/admin/audit', label: 'nav.audit', icon: IconHistory, permission: 'admin.audit.view' },
  {
    to: ADMIN_LAB_ROUTES.ai,
    label: 'nav.ai',
    icon: IconSparkles,
    permission: 'admin.settings.manage',
  },
  {
    to: ADMIN_LAB_ROUTES.trial,
    label: 'nav.trial',
    icon: IconFlask,
    permission: 'admin.trial.delete',
  },
] as const;

/** Names an icon-only item on hover, focus and touch. */
function RailTooltip({
  label,
  compact,
  children,
}: {
  label: string;
  compact: boolean;
  children: ReactNode;
}) {
  return (
    <Tooltip
      label={label}
      disabled={!compact}
      // Mantine mirrors this in RTL: always towards the content.
      position="right"
      events={{ hover: true, focus: true, touch: true }}
    >
      {children}
    </Tooltip>
  );
}

function ItemContent({
  icon: ItemIcon,
  label,
  compact,
}: {
  icon: Icon;
  label: string;
  compact: boolean;
}) {
  return (
    <>
      <ItemIcon size={compact ? 22 : 20} stroke={1.8} aria-hidden="true" />
      {compact ? <VisuallyHidden>{label}</VisuallyHidden> : <span>{label}</span>}
    </>
  );
}

interface RailProps {
  compact?: boolean;
  onNavigate?: () => void;
}

function RailLink({
  to,
  label,
  icon,
  compact = false,
  onNavigate,
}: RailProps & { to: string; label: string; icon: Icon }) {
  return (
    <RailTooltip label={label} compact={compact}>
      <NavLink to={to} end className={classes.item ?? ''} onClick={onNavigate}>
        <ItemContent icon={icon} label={label} compact={compact} />
      </NavLink>
    </RailTooltip>
  );
}

function Account({ user, compact = false, onNavigate }: RailProps & { user: CurrentUser }) {
  const { t } = useTranslation();
  const { signOut, isPending, error } = useSignOut();
  const name = user.display_name || user.username;
  const signOutLabel = t('nav.signOut');
  const shared = { compact, onNavigate };

  return (
    <div className={classes.account}>
      {allowedSections(user).length > 1 && (
        <RailLink
          to="/choose"
          label={t('nav.switchSection')}
          icon={IconArrowsExchange}
          {...shared}
        />
      )}
      <RailLink to="/password" label={t('nav.changePassword')} icon={IconKey} {...shared} />
      <RailTooltip label={signOutLabel} compact={compact}>
        <button type="button" className={classes.item} disabled={isPending} onClick={signOut}>
          <ItemContent icon={IconLogout} label={signOutLabel} compact={compact} />
        </button>
      </RailTooltip>
      {error && (
        <p role="alert" className={classes.error}>
          {errorMessage(error)}
        </p>
      )}
      <RailTooltip label={name} compact={compact}>
        <div className={classes.user}>
          <span className={classes.avatar} aria-hidden="true">
            {Array.from(name)[0]}
          </span>
          {compact ? (
            <VisuallyHidden>{name}</VisuallyHidden>
          ) : (
            <bdi className={classes.userName}>{name}</bdi>
          )}
        </div>
      </RailTooltip>
    </div>
  );
}

function Rail({ compact = false, onNavigate }: RailProps) {
  const { t } = useTranslation();
  const { data: user } = useCurrentUser();
  const section = user ? currentSection(user) : null;
  const adminItems = ADMIN_ITEMS.filter((item) => user?.permissions.includes(item.permission));
  const barcodeItems =
    section === 'barcode'
      ? BARCODE_ITEMS.filter((item) => user?.permissions.includes(item.permission))
      : [];
  const labItems =
    section === 'lab'
      ? LAB_ITEMS.filter((item) => user?.permissions.includes(item.permission))
      : [];
  const soilItems =
    section === 'lab'
      ? SOIL_ITEMS.filter((item) => user?.permissions.includes(item.permission))
      : [];
  const receiptItems =
    section === 'lab'
      ? RECEIPT_ITEMS.filter((item) => holdsAny(user?.permissions, item.permission))
      : [];
  const compactionItems =
    section === 'lab'
      ? COMPACTION_ITEMS.filter((item) => holdsAny(user?.permissions, item.permission))
      : [];
  const sampleItems =
    section === 'lab'
      ? SAMPLE_ITEMS.filter((item) => holdsAny(user?.permissions, item.permission))
      : [];
  const concreteItems =
    section === 'lab'
      ? CONCRETE_ITEMS.filter((item) => holdsAny(user?.permissions, item.permission))
      : [];
  const geoItems =
    section === 'lab'
      ? GEO_ITEMS.filter((item) => user?.permissions.includes(item.permission))
      : [];
  const shared = { compact, onNavigate };

  return (
    <nav className={classes.rail} data-compact={compact || undefined} aria-label={t('nav.label')}>
      <div className={classes.scroll}>
        <div className={classes.brand}>{compact ? 'MKCL' : t('app.name')}</div>
        {section &&
          (compact ? (
            <VisuallyHidden>{t(`sections.${section}.name`)}</VisuallyHidden>
          ) : (
            <p className={classes.section}>{t(`sections.${section}.name`)}</p>
          ))}
        {/* Home is the chosen section's dashboard; its own screens follow. */}
        <RailLink to="/" label={t('nav.home')} icon={IconHome} {...shared} />
        {barcodeItems.length > 0 && (
          <div className={classes.group} role="group" aria-label={t('nav.barcodeGroup')}>
            {barcodeItems.map((item) => (
              <RailLink
                key={item.to}
                to={item.to}
                label={t(item.label)}
                icon={item.icon}
                {...shared}
              />
            ))}
          </div>
        )}
        {labItems.length > 0 && (
          <div className={classes.group} role="group" aria-label={t('nav.labGroup')}>
            {labItems.map((item) => (
              <RailLink
                key={item.to}
                to={item.to}
                label={t(item.label)}
                icon={item.icon}
                {...shared}
              />
            ))}
          </div>
        )}
        {soilItems.length > 0 && (
          <div className={classes.group} role="group" aria-label={t('nav.soilGroup')}>
            {soilItems.map((item) => (
              <RailLink
                key={item.to}
                to={item.to}
                label={t(item.label)}
                icon={item.icon}
                {...shared}
              />
            ))}
          </div>
        )}
        {receiptItems.length > 0 && (
          <div className={classes.group} role="group" aria-label={t('nav.receiptsGroup')}>
            {receiptItems.map((item) => (
              <RailLink
                key={item.to}
                to={item.to}
                label={t(item.label)}
                icon={item.icon}
                {...shared}
              />
            ))}
          </div>
        )}
        {compactionItems.length > 0 && (
          <div className={classes.group} role="group" aria-label={t('nav.compactionGroup')}>
            {compactionItems.map((item) => (
              <RailLink
                key={item.to}
                to={item.to}
                label={t(item.label)}
                icon={item.icon}
                {...shared}
              />
            ))}
          </div>
        )}
        {sampleItems.length > 0 && (
          <div className={classes.group} role="group" aria-label={t('nav.samplesGroup')}>
            {sampleItems.map((item) => (
              <RailLink
                key={item.to}
                to={item.to}
                label={t(item.label)}
                icon={item.icon}
                {...shared}
              />
            ))}
          </div>
        )}
        {concreteItems.length > 0 && (
          <div className={classes.group} role="group" aria-label={t('nav.concreteGroup')}>
            {concreteItems.map((item) => (
              <RailLink
                key={item.to}
                to={item.to}
                label={t(item.label)}
                icon={item.icon}
                {...shared}
              />
            ))}
          </div>
        )}
        {geoItems.length > 0 && (
          <div className={classes.group} role="group" aria-label={t('nav.geoGroup')}>
            {geoItems.map((item) => (
              <RailLink
                key={item.to}
                to={item.to}
                label={t(item.label)}
                icon={item.icon}
                {...shared}
              />
            ))}
          </div>
        )}
        {section && (
          <div className={classes.group} role="group" aria-label={t('nav.masterGroup')}>
            {MASTER_ITEMS.map((item) => (
              <RailLink
                key={item.to}
                to={item.to}
                label={t(item.label)}
                icon={item.icon}
                {...shared}
              />
            ))}
          </div>
        )}
        {adminItems.length > 0 && (
          <div className={classes.group}>
            {adminItems.map((item) => (
              <RailLink
                key={item.to}
                to={item.to}
                label={t(item.label)}
                icon={item.icon}
                {...shared}
              />
            ))}
          </div>
        )}
        {user && <Account user={user} {...shared} />}
      </div>
    </nav>
  );
}

interface AppShellLayoutProps {
  title: string;
  children: ReactNode;
}

export function AppShellLayout({ title, children }: AppShellLayoutProps) {
  const { t } = useTranslation();
  const { data: user } = useCurrentUser();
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
          {user && <NotificationsLink />}
          <LanguageToggle />
          <ColorSchemeToggle />
        </div>
      </AppShell.Header>

      <AppShell.Navbar className={classes.navbar} withBorder={false}>
        <Rail compact={!wide} />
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
        <Rail onNavigate={close} />
      </Drawer>

      <AppShell.Main className={classes.main}>{children}</AppShell.Main>
    </AppShell>
  );
}
