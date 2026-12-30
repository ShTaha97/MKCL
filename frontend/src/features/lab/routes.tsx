// The lab's common screens (Phase 5) and the admin screens for AI and trial records.
import type { ReactNode } from 'react';
import type { RouteObject } from 'react-router';

import { RequirePermission } from '@/features/admin/RequirePermission';
import { AiSettingsPage } from '@/features/ai/AiSettingsPage';
import { InboxPage } from '@/features/lab/InboxPage';
import { LabSettingsPage } from '@/features/lab/LabSettingsPage';
import { ADMIN_LAB_ROUTES, LAB_ROUTES } from '@/features/lab/shared';
import { TasksPage } from '@/features/lab/TasksPage';
import { TrialPage } from '@/features/lab/TrialPage';

function guarded(path: string, permission: string, element: ReactNode): RouteObject {
  return {
    path,
    element: <RequirePermission permission={permission}>{element}</RequirePermission>,
  };
}

export const labRoutes: RouteObject[] = [
  guarded(LAB_ROUTES.tasks, 'lab.access', <TasksPage />),
  guarded(LAB_ROUTES.inbox, 'lab.inbox.manage', <InboxPage />),
  guarded(LAB_ROUTES.settings, 'lab.access', <LabSettingsPage />),
  guarded(ADMIN_LAB_ROUTES.ai, 'admin.settings.manage', <AiSettingsPage />),
  guarded(ADMIN_LAB_ROUTES.trial, 'admin.trial.delete', <TrialPage />),
];
