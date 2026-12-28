// The verification-page photos admin (P4-T01, D-115). Wired into App.tsx and the shell
// by the integrator: `verifyRoutes` next to the other section routes, and
// `VERIFY_NAV_ITEM` in the barcode group of the rail.
import { IconPhoto } from '@tabler/icons-react';
import type { RouteObject } from 'react-router';

import { RequirePermission } from '@/features/admin/RequirePermission';
import { VerifyPhotosPage } from '@/features/verify/VerifyPhotosPage';

export const VERIFY_PHOTOS_PATH = '/barcode/verify-photos';
export const VERIFY_PHOTOS_PERMISSION = 'barcode.verify_photos.manage';

export const VERIFY_NAV_ITEM = {
  to: VERIFY_PHOTOS_PATH,
  label: 'nav.verifyPhotos',
  icon: IconPhoto,
  permission: VERIFY_PHOTOS_PERMISSION,
} as const;

export const verifyRoutes: RouteObject[] = [
  {
    path: VERIFY_PHOTOS_PATH,
    element: (
      <RequirePermission permission={VERIFY_PHOTOS_PERMISSION}>
        <VerifyPhotosPage />
      </RequirePermission>
    ),
  },
];
