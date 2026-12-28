// The soil screens (Phase 6), each behind its permission. The server checks again (D-003).
import {
  IconCalendarEvent,
  IconBackhoe,
  IconMapRoute,
  IconTopologyStar3,
} from '@tabler/icons-react';
import type { ReactNode } from 'react';
import type { RouteObject } from 'react-router';

import { RequirePermission } from '@/features/admin/RequirePermission';

import { DispatchPage } from './dispatch/DispatchPage';
import { RigsPage } from './dispatch/RigsPage';
import { LogPage } from './field/LogPage';
import { RoutePage } from './field/RoutePage';
import { ProjectPage } from './project/ProjectPage';
import { ProjectsPage } from './ProjectsPage';
import { SOIL_ROUTES } from './shared';

function guarded(path: string, permission: string, element: ReactNode): RouteObject {
  return {
    path,
    element: <RequirePermission permission={permission}>{element}</RequirePermission>,
  };
}

export const soilRoutes: RouteObject[] = [
  guarded(SOIL_ROUTES.projects, 'lab.soil.view', <ProjectsPage />),
  guarded(`${SOIL_ROUTES.projects}/:id`, 'lab.soil.view', <ProjectPage />),
  guarded(SOIL_ROUTES.dispatch, 'lab.soil.view', <DispatchPage />),
  guarded(SOIL_ROUTES.rigs, 'lab.soil.dispatch', <RigsPage />),
  guarded(SOIL_ROUTES.route, 'lab.soil.drill', <RoutePage />),
  guarded(`${SOIL_ROUTES.logs}/:id`, 'lab.soil.drill', <LogPage />),
];

/** The menu's soil group, each item by its permission. */
export const SOIL_ITEMS = [
  {
    to: SOIL_ROUTES.projects,
    label: 'nav.soilProjects',
    icon: IconTopologyStar3,
    permission: 'lab.soil.view',
  },
  {
    to: SOIL_ROUTES.dispatch,
    label: 'nav.soilDispatch',
    icon: IconCalendarEvent,
    permission: 'lab.soil.dispatch',
  },
  {
    to: SOIL_ROUTES.rigs,
    label: 'nav.soilRigs',
    icon: IconBackhoe,
    permission: 'lab.soil.dispatch',
  },
  {
    to: SOIL_ROUTES.route,
    label: 'nav.soilRoute',
    icon: IconMapRoute,
    permission: 'lab.soil.drill',
  },
] as const;
