// The compaction screens «الدمك» (Phase 10), each behind its permission. The server checks
// again (D-003).
import {
  IconClipboardList,
  IconFileCertificate,
  IconRosetteDiscountCheck,
  IconRoad,
} from '@tabler/icons-react';
import type { ReactNode } from 'react';
import type { RouteObject } from 'react-router';

import { RequirePermission } from '@/features/admin/RequirePermission';

import { ContractDetailPage } from './ContractDetailPage';
import { ContractNewPage } from './ContractNewPage';
import { ContractsPage } from './ContractsPage';
import { DetailPage } from './DetailPage';
import { EntryPage } from './EntryPage';
import { FinalPage } from './FinalPage';
import { ListPage } from './ListPage';
import { MinePage } from './MinePage';
import { NewPage } from './NewPage';
import { ReportPage } from './ReportPage';
import { COMPACTION_ROUTES, FINAL, MANAGE, READERS } from './shared';

function guarded(path: string, permission: string | readonly string[], element: ReactNode) {
  return {
    path,
    element: <RequirePermission permission={permission}>{element}</RequirePermission>,
  } satisfies RouteObject;
}

export const compactionRoutes: RouteObject[] = [
  guarded(COMPACTION_ROUTES.list, READERS, <ListPage />),
  guarded(COMPACTION_ROUTES.new, MANAGE, <NewPage />),
  guarded(COMPACTION_ROUTES.mine, MANAGE, <MinePage />),
  guarded(COMPACTION_ROUTES.final, FINAL, <FinalPage />),
  guarded(COMPACTION_ROUTES.contracts, MANAGE, <ContractsPage />),
  guarded(COMPACTION_ROUTES.newContract, MANAGE, <ContractNewPage />),
  guarded(`${COMPACTION_ROUTES.contracts}/:id`, MANAGE, <ContractDetailPage />),
  guarded(`${COMPACTION_ROUTES.list}/:id`, READERS, <DetailPage />),
  guarded(`${COMPACTION_ROUTES.list}/:id/entry`, MANAGE, <EntryPage />),
  guarded(`${COMPACTION_ROUTES.list}/:id/report`, READERS, <ReportPage />),
];

/** The menu's compaction group; an item shows to anyone holding one of its codes. */
export const COMPACTION_ITEMS = [
  { to: COMPACTION_ROUTES.list, label: 'nav.compaction', icon: IconRoad, permission: READERS },
  {
    to: COMPACTION_ROUTES.mine,
    label: 'nav.compactionMine',
    icon: IconClipboardList,
    permission: [MANAGE],
  },
  {
    to: COMPACTION_ROUTES.final,
    label: 'nav.compactionFinal',
    icon: IconRosetteDiscountCheck,
    permission: [FINAL],
  },
  {
    to: COMPACTION_ROUTES.contracts,
    label: 'nav.compactionContracts',
    icon: IconFileCertificate,
    permission: [MANAGE],
  },
] as const;
