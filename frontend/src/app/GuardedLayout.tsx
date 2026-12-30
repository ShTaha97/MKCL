// Everything but the sign-in screen: who may see it, and inside which frame.
import { Alert, Button, Center, Stack } from '@mantine/core';
import { useLayoutEffect } from 'react';
import { useTranslation } from 'react-i18next';
import { Navigate, Outlet, useLocation } from 'react-router';

import { AppShellLayout } from '@/app/AppShellLayout';
import { currentSection, needsSectionChoice, storeSection } from '@/features/auth/section';
import { useCurrentUser } from '@/features/auth/session';
import { errorMessage } from '@/i18n/errors';
import { FullPageLoader } from '@/shared/FullPageLoader';

const TITLES: Partial<Record<string, string>> = {
  '/': 'app.name',
  '/password': 'auth.password.title',
  '/notifications': 'notifications.title',
  '/admin/users': 'nav.users',
  '/admin/roles': 'nav.roles',
  '/admin/audit': 'nav.audit',
  '/master/customers': 'nav.customers',
  '/master/offices': 'nav.offices',
  '/master/plots': 'nav.plots',
  '/master/projects': 'nav.projects',
  '/barcode/reports': 'nav.reports',
  '/barcode/reports/new': 'nav.addReport',
  '/barcode/types': 'nav.types',
  '/barcode/verify-photos': 'nav.verifyPhotos',
  '/lab/tasks': 'nav.tasks',
  '/lab/inbox': 'nav.inbox',
  '/lab/settings': 'nav.labSettings',
  '/lab/geo/uscs': 'nav.geoUscs',
  '/lab/geo/sieve': 'nav.geoSieve',
  '/lab/geo/log': 'nav.geoLog',
  '/admin/ai': 'nav.ai',
  '/admin/trial': 'nav.trial',
  '/soil/projects': 'nav.soilProjects',
  '/soil/dispatch': 'nav.soilDispatch',
  '/soil/rigs': 'nav.soilRigs',
  '/soil/field': 'nav.soilRoute',
  '/soil/field/logs': 'soil.log.title',
  '/soil/final': 'nav.soilFinal',
  '/receipts': 'nav.receipts',
  '/receipts/new': 'nav.receiptsNew',
  '/receipts/board': 'nav.receiptsBoard',
  '/receipts/mine': 'nav.receiptsMine',
  '/receipts/final': 'nav.receiptsFinal',
  '/receipts/past': 'nav.receiptsPast',
};

export function GuardedLayout() {
  const { t } = useTranslation();
  const { data: user, isPending, error, refetch } = useCurrentUser();
  const location = useLocation();
  const path = location.pathname.replace(/(?<=.)\/+$/, '');
  const section = user ? currentSection(user) : null;

  // Someone with a single section never chooses it, so remember it here.
  useLayoutEffect(() => {
    if (section) storeSection(section);
  }, [section]);

  if (isPending) return <FullPageLoader />;

  if (user === undefined) {
    return (
      <Center mih="100dvh" p="md">
        <Stack align="center">
          <Alert color="clay" variant="light">
            {errorMessage(error)}
          </Alert>
          <Button variant="default" onClick={() => void refetch()}>
            {t('common.retry')}
          </Button>
        </Stack>
      </Center>
    );
  }

  // The link asked for, to come back to after signing in (D-140 #2).
  const from = `${location.pathname}${location.search}${location.hash}`;
  if (user === null) {
    return <Navigate to="/login" replace state={from === '/' ? undefined : { from }} />;
  }

  if (user.must_change_password) {
    return path === '/password' ? <Outlet /> : <Navigate to="/password" replace state={{ from }} />;
  }
  if (path === '/choose') return <Outlet />;
  if (needsSectionChoice(user)) {
    // Remember the link asked for, to go there once the section is chosen.
    return <Navigate to="/choose" replace state={{ from }} />;
  }

  // A detail page takes its parent's title.
  const title = TITLES[path] ?? TITLES[path.replace(/\/[^/]+$/, '')] ?? 'app.name';

  return (
    <AppShellLayout title={t(title)}>
      <Outlet />
    </AppShellLayout>
  );
}
