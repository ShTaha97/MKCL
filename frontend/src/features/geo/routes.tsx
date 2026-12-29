// GeoSystem trial tools (Phase 12, D-147 #5): standalone calculators, frontend only, behind
// `lab.geo_tools.use`. Not linked to projects.
import { IconCategory2, IconChartLine, IconStack2 } from '@tabler/icons-react';
import type { ReactNode } from 'react';
import type { RouteObject } from 'react-router';

import { RequirePermission } from '@/features/admin/RequirePermission';

import { LogPage } from './LogPage';
import { LogPrintPage } from './LogPrintPage';
import { GEO_PERMISSION, GEO_ROUTES } from './paths';
import { SievePage } from './SievePage';
import { SievePrintPage } from './SievePrintPage';
import { UscsPage } from './UscsPage';

function guarded(path: string, element: ReactNode): RouteObject {
  return {
    path,
    element: <RequirePermission permission={GEO_PERMISSION}>{element}</RequirePermission>,
  };
}

export const geoRoutes: RouteObject[] = [
  guarded(GEO_ROUTES.uscs, <UscsPage />),
  guarded(GEO_ROUTES.sieve, <SievePage />),
  guarded(GEO_ROUTES.sievePrint, <SievePrintPage />),
  guarded(GEO_ROUTES.log, <LogPage />),
  guarded(GEO_ROUTES.logPrint, <LogPrintPage />),
];

/** The menu's GeoSystem group «أدوات GeoSystem (تجريبي)». */
export const GEO_ITEMS = [
  { to: GEO_ROUTES.uscs, label: 'nav.geoUscs', icon: IconCategory2, permission: GEO_PERMISSION },
  { to: GEO_ROUTES.sieve, label: 'nav.geoSieve', icon: IconChartLine, permission: GEO_PERMISSION },
  { to: GEO_ROUTES.log, label: 'nav.geoLog', icon: IconStack2, permission: GEO_PERMISSION },
] as const;
