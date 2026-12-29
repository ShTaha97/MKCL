// The level-receipt screens «استلام المناسيب» (Phase 8), each behind its permission. The
// server checks again (D-003).
import {
  IconArchive,
  IconClipboardList,
  IconLayoutKanban,
  IconRosetteDiscountCheck,
  IconRulerMeasure,
} from '@tabler/icons-react';
import type { ReactNode } from 'react';
import type { RouteObject } from 'react-router';

import { RequirePermission } from '@/features/admin/RequirePermission';

import { BoardPage } from './BoardPage';
import { DetailPage } from './DetailPage';
import { FinalPage } from './FinalPage';
import { LetterPage } from './LetterPage';
import { ListPage } from './ListPage';
import { MinePage } from './mine/MinePage';
import { VisitPage } from './mine/VisitPage';
import { NewPage } from './NewPage';
import { PastPage } from './PastPage';
import { FINAL, MANAGE, PAST_READERS, PERFORM, READERS, RECEIPT_ROUTES, REGISTER } from './shared';

function guarded(path: string, permission: string | readonly string[], element: ReactNode) {
  return {
    path,
    element: <RequirePermission permission={permission}>{element}</RequirePermission>,
  } satisfies RouteObject;
}

export const receiptRoutes: RouteObject[] = [
  guarded(RECEIPT_ROUTES.list, READERS, <ListPage />),
  guarded(RECEIPT_ROUTES.new, REGISTER, <NewPage />),
  guarded(RECEIPT_ROUTES.board, MANAGE, <BoardPage />),
  guarded(RECEIPT_ROUTES.mine, PERFORM, <MinePage />),
  guarded(`${RECEIPT_ROUTES.mine}/:id`, PERFORM, <VisitPage />),
  guarded(RECEIPT_ROUTES.final, FINAL, <FinalPage />),
  guarded(RECEIPT_ROUTES.past, PAST_READERS, <PastPage />),
  // A technician reads their own request (its notes); the server limits it.
  guarded(`${RECEIPT_ROUTES.list}/:id`, [...READERS, PERFORM], <DetailPage />),
  guarded(`${RECEIPT_ROUTES.list}/:id/letter`, READERS, <LetterPage />),
];

/** The menu's receipts group; an item shows to anyone holding one of its codes. */
export const RECEIPT_ITEMS = [
  {
    to: RECEIPT_ROUTES.list,
    label: 'nav.receipts',
    icon: IconRulerMeasure,
    permission: READERS,
  },
  {
    to: RECEIPT_ROUTES.board,
    label: 'nav.receiptsBoard',
    icon: IconLayoutKanban,
    permission: [MANAGE],
  },
  {
    to: RECEIPT_ROUTES.mine,
    label: 'nav.receiptsMine',
    icon: IconClipboardList,
    permission: [PERFORM],
  },
  {
    to: RECEIPT_ROUTES.final,
    label: 'nav.receiptsFinal',
    icon: IconRosetteDiscountCheck,
    permission: [FINAL],
  },
  {
    to: RECEIPT_ROUTES.past,
    label: 'nav.receiptsPast',
    icon: IconArchive,
    permission: PAST_READERS,
  },
] as const;
