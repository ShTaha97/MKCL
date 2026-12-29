import { useState } from 'react';
import { createBrowserRouter, Navigate, RouterProvider, type RouteObject } from 'react-router';

import { GuardedLayout } from '@/app/GuardedLayout';
import { AuditPage } from '@/features/admin/AuditPage';
import { RequirePermission } from '@/features/admin/RequirePermission';
import { RoleEditorPage } from '@/features/admin/RoleEditorPage';
import { RolesPage } from '@/features/admin/RolesPage';
import { UserPage } from '@/features/admin/UserPage';
import { UsersPage } from '@/features/admin/UsersPage';
import { ChooseSectionPage } from '@/features/auth/ChooseSectionPage';
import { LoginPage } from '@/features/auth/LoginPage';
import { barcodeRoutes } from '@/features/barcode/routes';
import { compactionRoutes } from '@/features/compaction/routes';
import { concreteRoutes } from '@/features/concrete/routes';
import { geoRoutes } from '@/features/geo/routes';
import { labRoutes } from '@/features/lab/routes';
import { masterRoutes } from '@/features/master/routes';
import { receiptRoutes } from '@/features/receipts/routes';
import { sampleRoutes } from '@/features/samples/routes';
import { soilRoutes } from '@/features/soil/routes';
import { PasswordPage } from '@/features/auth/PasswordPage';
import { NotificationsPage } from '@/features/notifications/NotificationsPage';
import { verifyRoutes } from '@/features/verify/routes';
import { HomePage } from '@/pages/HomePage';

// The design showcase exists only in development; the production build drops the import.
const devRoutes: RouteObject[] = import.meta.env.DEV
  ? [
      {
        path: '/design',
        lazy: async () => ({ Component: (await import('@/pages/DesignPage')).DesignPage }),
        hydrateFallbackElement: <></>,
      },
    ]
  : [];

const routes: RouteObject[] = [
  { path: '/login', element: <LoginPage /> },
  {
    element: <GuardedLayout />,
    children: [
      { path: '/', element: <HomePage /> },
      { path: '/choose', element: <ChooseSectionPage /> },
      { path: '/password', element: <PasswordPage /> },
      { path: '/notifications', element: <NotificationsPage /> },
      ...barcodeRoutes,
      ...verifyRoutes,
      ...labRoutes,
      ...masterRoutes,
      ...soilRoutes,
      ...receiptRoutes,
      ...compactionRoutes,
      ...concreteRoutes,
      ...sampleRoutes,
      ...geoRoutes,
      {
        path: '/admin/users',
        element: (
          <RequirePermission permission="admin.users.manage">
            <UsersPage />
          </RequirePermission>
        ),
      },
      {
        path: '/admin/users/:id',
        element: (
          <RequirePermission permission="admin.users.manage">
            <UserPage />
          </RequirePermission>
        ),
      },
      {
        path: '/admin/roles',
        element: (
          <RequirePermission permission="admin.roles.manage">
            <RolesPage />
          </RequirePermission>
        ),
      },
      {
        path: '/admin/roles/new',
        element: (
          <RequirePermission permission="admin.roles.manage">
            <RoleEditorPage />
          </RequirePermission>
        ),
      },
      {
        path: '/admin/roles/:id',
        element: (
          <RequirePermission permission="admin.roles.manage">
            <RoleEditorPage />
          </RequirePermission>
        ),
      },
      {
        path: '/admin/audit',
        element: (
          <RequirePermission permission="admin.audit.view">
            <AuditPage />
          </RequirePermission>
        ),
      },
    ],
  },
  ...devRoutes,
  { path: '*', element: <Navigate to="/" replace /> },
];

export default function App() {
  // Created per mount, so it starts from the address the browser has now.
  const [router] = useState(() => createBrowserRouter(routes));
  return <RouterProvider router={router} />;
}
