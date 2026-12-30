// The lab sample screens «العينات» (Phase 9), behind the samples rights. The server
// checks again (D-003).
import { IconTestPipe } from '@tabler/icons-react';
import type { RouteObject } from 'react-router';

import { RequirePermission } from '@/features/admin/RequirePermission';

import { DetailPage } from './DetailPage';
import { ListPage } from './ListPage';
import { NewPage } from './NewPage';
import { READERS, SAMPLE_ROUTES } from './shared';

export const sampleRoutes: RouteObject[] = [
  {
    path: SAMPLE_ROUTES.list,
    element: (
      <RequirePermission permission={READERS}>
        <ListPage />
      </RequirePermission>
    ),
  },
  {
    path: SAMPLE_ROUTES.new,
    element: (
      <RequirePermission permission={READERS}>
        <NewPage />
      </RequirePermission>
    ),
  },
  {
    path: `${SAMPLE_ROUTES.list}/:id`,
    element: (
      <RequirePermission permission={READERS}>
        <DetailPage />
      </RequirePermission>
    ),
  },
];

/** The menu's samples group; an item shows to anyone holding one of its codes. */
export const SAMPLE_ITEMS = [
  { to: SAMPLE_ROUTES.list, label: 'nav.samples', icon: IconTestPipe, permission: READERS },
] as const;
