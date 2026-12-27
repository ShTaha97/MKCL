import { createBrowserRouter, RouterProvider, type RouteObject } from 'react-router';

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

const router = createBrowserRouter([{ path: '/', element: <HomePage /> }, ...devRoutes]);

export default function App() {
  return <RouterProvider router={router} />;
}
