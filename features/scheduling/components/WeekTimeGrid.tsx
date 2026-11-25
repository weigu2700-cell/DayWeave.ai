import type { AgendaItem } from "@/features/agenda/types";
import { getDailyAgenda } from "@/features/agenda/utils/agenda-date";
import { toDateKey } from "../utils/calendar-date";

const timeFormat = new Intl.DateTimeFormat("zh-CN", { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });

function minutes(date: Date) {
  return date.getHours() * 60 + date.getMinutes() + date.getSeconds() / 60;
}

function segments(items: AgendaItem[], day: string) {
  const dayStart = new Date(day + "T00:00:00");
  const dayEnd = new Date(dayStart);
  dayEnd.setDate(dayEnd.getDate() + 1);
  const lanes: number[] = [];
  return getDailyAgenda(items, day)
    .map((item) => {
      const start = new Date(item.startAt);
      const end = new Date(item.endAt);
      const from = start < dayStart ? 0 : minutes(start);
      const until = end >= dayEnd ? 1440 : minutes(end);
      const lane = lanes.findIndex((freeAt) => freeAt <= from);
      const position = lane < 0 ? lanes.length : lane;
      lanes[position] = until;
      return { item, from, until, position, label: timeFormat.format(start) };
    })
    .map((segment) => ({ ...segment, columns: lanes.length }));
}

export default function WeekTimeGrid({
  days,
  items,
  selected,
  onSelect,
  onDetail,
}: {
  days: Date[];
  items: AgendaItem[];
  selected: string;
  onSelect: (value: string) => void;
  onDetail: (item: AgendaItem) => void;
}) {
  const columns = days.map((date) => {
    const day = toDateKey(date);
    return { date, day, records: segments(items, day) };
  });
  const segmentsInWeek = columns.flatMap(({ records }) => records);
  const firstHour = Math.min(8, ...segmentsInWeek.map(({ from }) => Math.floor(from / 60)));
  const lastHour = Math.max(19, ...segmentsInWeek.map(({ until }) => Math.ceil(until / 60)));
  const hours = lastHour - firstHour;
  return (
    <div className="dw-calendar-scroll">
      <section aria-label="周日程时间网格" className="dw-glass-panel dw-time-grid overflow-hidden">
        <div className="grid grid-cols-[52px_repeat(7,minmax(0,1fr))] border-b border-zinc-200">
          <div className="grid place-items-center text-[10px] text-zinc-500">本地时间</div>
          {columns.map(({ day, date }) => (
            <button
              key={day}
              type="button"
              onClick={() => onSelect(day)}
              aria-pressed={day === selected}
              className="border-l border-zinc-200 px-2 py-3 text-xs font-medium text-zinc-700 hover:bg-zinc-50 aria-pressed:bg-zinc-100"
            >
              {date.getMonth() + 1}/{date.getDate()}
            </button>
          ))}
        </div>
        <div className="grid max-h-[450px] grid-cols-[52px_repeat(7,minmax(0,1fr))] overflow-y-auto">
          <div className="bg-white text-right text-[10px] tabular-nums text-zinc-500">
            {Array.from({ length: hours }, (_, idx) => (
              <div key={idx} className="h-8 pr-2 pt-1">
                {String(firstHour + idx).padStart(2, "0")}:00
              </div>
            ))}
          </div>
          {columns.map(({ day, records }) => (
            <div
              key={day}
              data-selected={day === selected}
              className="dw-hour-column relative"
              style={{ height: hours * 32 }}
            >
              {records.map(({ item, from, until, position, columns: count, label }) => (
                <button
                  key={item.id}
                  type="button"
                  title={label + " " + item.title}
                  aria-label={`打开时间块：${item.title}`}
                  data-kind={item.type}
                  onClick={() => onDetail(item)}
                  className="dw-grid-event absolute overflow-hidden rounded-md px-1.5 text-left text-[11px] leading-none focus-visible:z-10 focus-visible:outline-2"
                  style={{
                    top: (from / 60 - firstHour) * 32 + 1,
                    height: Math.max(18, ((until - from) / 60) * 32 - 2),
                    left: `calc(${(position * 100) / count}% + 2px)`,
                    width: `calc(${100 / count}% - 4px)`,
                  }}
                >
                  <span className="block truncate font-semibold leading-4">{item.title}</span>
                  {until - from >= 50 && <span className="block truncate tabular-nums leading-3">{label}</span>}
                </button>
              ))}
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
