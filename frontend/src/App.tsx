import { useState } from 'react';
import { createBrowserRouter, Navigate, RouterProvider, type RouteObject } from 'react-router';

import { GuardedLayout } from '@/app/GuardedLayout';
import { AdminPlaceholderPage } from '@/features/admin/AdminPlaceholderPage';
import { ChooseSectionPage } from '@/features/auth/ChooseSectionPage';
import { LoginPage } from '@/features/auth/LoginPage';
import { PasswordPage } from '@/features/auth/PasswordPage';
import { NotificationsPage } from '@/features/notifications/NotificationsPage';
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
      {
        path: '/admin/users',
        element: <AdminPlaceholderPage permission="admin.users.manage" />,
      },
      {
        path: '/admin/roles',
        element: <AdminPlaceholderPage permission="admin.roles.manage" />,
      },
      { path: '/admin/audit', element: <AdminPlaceholderPage permission="admin.audit.view" /> },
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
