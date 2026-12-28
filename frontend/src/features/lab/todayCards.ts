// Cards a later phase shows on «لوحة اليوم», by the `kind` the server sends (see
// `apps.lab.services.register_today_card`). Empty for now: P8 adds the level-receipt
// morning card here. A kind with no entry shows nothing.
import type { ReactNode } from 'react';

import type { TodayCard } from '@/api/generated/model';

export const TODAY_CARDS: Partial<Record<string, (card: TodayCard) => ReactNode>> = {};
