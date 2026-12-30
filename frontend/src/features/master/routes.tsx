// The master-data screens (P2-T03): anyone in either section may open them (D-091).
import type { ReactNode } from 'react';
import type { RouteObject } from 'react-router';

import { RequirePermission } from '@/features/admin/RequirePermission';
import { CustomerPage } from '@/features/master/customers/CustomerPage';
import { CustomersPage } from '@/features/master/customers/CustomersPage';
import { OfficePage } from '@/features/master/offices/OfficePage';
import { OfficesPage } from '@/features/master/offices/OfficesPage';
import { PlotPage } from '@/features/master/plots/PlotPage';
import { PlotsPage } from '@/features/master/plots/PlotsPage';
import { ProjectPage } from '@/features/master/projects/ProjectPage';
import { ProjectsPage } from '@/features/master/projects/ProjectsPage';
import { MASTER_READERS, ROUTES } from '@/features/master/shared';

function guarded(path: string, element: ReactNode): RouteObject {
  return {
    path,
    element: <RequirePermission permission={MASTER_READERS}>{element}</RequirePermission>,
  };
}

export const masterRoutes: RouteObject[] = [
  guarded(ROUTES.customers, <CustomersPage />),
  guarded(`${ROUTES.customers}/:id`, <CustomerPage />),
  guarded(ROUTES.offices, <OfficesPage />),
  guarded(`${ROUTES.offices}/:id`, <OfficePage />),
  guarded(ROUTES.plots, <PlotsPage />),
  guarded(`${ROUTES.plots}/:id`, <PlotPage />),
  guarded(ROUTES.projects, <ProjectsPage />),
  guarded(`${ROUTES.projects}/:id`, <ProjectPage />),
];
