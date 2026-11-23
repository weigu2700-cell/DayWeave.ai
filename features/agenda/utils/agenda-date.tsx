
import type { AgendaItem } from "../types";

export function getDailyAgenda(items: AgendaItem[], selectedDate: string): AgendaItem[] {
  // 按浏览器本地日期生成一天的起止边界
  const dayStart = new Date(`${selectedDate}T00:00:00`);

  const dayEnd = new Date(dayStart);
  dayEnd.setDate(dayEnd.getDate() + 1);

  const startMs = dayStart.getTime();
  const endMs = dayEnd.getTime();

  return items
    .filter((item) => {
      const itemStart = new Date(item.startAt).getTime();
      const itemEnd = new Date(item.endAt).getTime();

      return itemStart < endMs && itemEnd > startMs;
    })
    .sort(
      (a, b) =>
        new Date(a.startAt).getTime() -
        new Date(b.startAt).getTime(),
    );
}
