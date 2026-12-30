// Cards a later phase shows on «لوحة اليوم», by the `kind` the server sends (see
// `apps.lab.services.register_today_card`). P8: the level-receipt morning card. A kind with
// no entry shows nothing.
import { createElement, type ReactNode } from 'react';

import type { TodayCard } from '@/api/generated/model';
import { MorningCard } from '@/features/receipts/MorningCard';

export const TODAY_CARDS: Partial<Record<string, (card: TodayCard) => ReactNode>> = {
  'receipts.morning': (card) => createElement(MorningCard, { card }),
};
