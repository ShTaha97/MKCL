// The barcode & reports screens (P3-T07). The dashboard is the section's home page.
import type { ReactNode } from 'react';
import type { RouteObject } from 'react-router';

import { RequirePermission } from '@/features/admin/RequirePermission';
import { AddReportPage } from '@/features/barcode/AddReportPage';
import { ReportPage } from '@/features/barcode/report/ReportPage';
import { ReportsPage } from '@/features/barcode/ReportsPage';
import { BARCODE_ROUTES } from '@/features/barcode/shared';
import { TypesPage } from '@/features/barcode/TypesPage';

function guarded(path: string, permission: string, element: ReactNode): RouteObject {
  return {
    path,
    element: <RequirePermission permission={permission}>{element}</RequirePermission>,
  };
}

export const barcodeRoutes: RouteObject[] = [
  guarded(BARCODE_ROUTES.reports, 'barcode.access', <ReportsPage />),
  guarded(BARCODE_ROUTES.add, 'barcode.report.create', <AddReportPage />),
  guarded(`${BARCODE_ROUTES.reports}/:id`, 'barcode.access', <ReportPage />),
  guarded(BARCODE_ROUTES.types, 'barcode.type.manage', <TypesPage />),
];
