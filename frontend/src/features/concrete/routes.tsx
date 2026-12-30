// The concrete screens «الخرسانة» (Phase 11), each behind its permission. The server
// checks again (D-003).
import { IconBucketDroplet, IconTemperature } from '@tabler/icons-react';
import type { ReactNode } from 'react';
import type { RouteObject } from 'react-router';

import { RequirePermission } from '@/features/admin/RequirePermission';

import { CrushPage } from './CrushPage';
import { ExecutePage } from './ExecutePage';
import { NewPourPage } from './NewPourPage';
import { PourPage } from './PourPage';
import { PoursPage } from './PoursPage';
import { ReportPage } from './ReportPage';
import { CONCRETE_ROUTES, CRUSH, MANAGE, POUR, READERS } from './shared';
import { TankBoardPage } from './TankBoardPage';

function guarded(path: string, permission: string | readonly string[], element: ReactNode) {
  return {
    path,
    element: <RequirePermission permission={permission}>{element}</RequirePermission>,
  } satisfies RouteObject;
}

export const concreteRoutes: RouteObject[] = [
  guarded(CONCRETE_ROUTES.list, READERS, <PoursPage />),
  guarded(CONCRETE_ROUTES.new, MANAGE, <NewPourPage />),
  guarded(CONCRETE_ROUTES.board, READERS, <TankBoardPage />),
  guarded(`${CONCRETE_ROUTES.list}/:id`, READERS, <PourPage />),
  guarded(`${CONCRETE_ROUTES.list}/:id/execute`, POUR, <ExecutePage />),
  guarded(`${CONCRETE_ROUTES.list}/:id/ages/:age/crush`, [CRUSH, MANAGE], <CrushPage />),
  guarded(`${CONCRETE_ROUTES.list}/:id/ages/:age/report`, READERS, <ReportPage />),
];

/** The menu's concrete group; an item shows to anyone holding one of its codes. */
export const CONCRETE_ITEMS = [
  {
    to: CONCRETE_ROUTES.list,
    label: 'nav.concrete',
    icon: IconBucketDroplet,
    permission: READERS,
  },
  {
    to: CONCRETE_ROUTES.board,
    label: 'nav.concreteTank',
    icon: IconTemperature,
    permission: READERS,
  },
];
