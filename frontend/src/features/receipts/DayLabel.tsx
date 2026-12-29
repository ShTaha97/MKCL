// rcvDayT: «اليوم», «بكرا», «متأخر — date», else the date (Latin digits, D-033).
import { dayKind, useDayText } from './shared';

export function DayLabel({ day, now }: { day: string; now: string }) {
  const text = useDayText();
  return (
    <bdi className="num" dir={dayKind(day, now) === 'later' ? 'ltr' : undefined}>
      {text(day, now)}
    </bdi>
  );
}
