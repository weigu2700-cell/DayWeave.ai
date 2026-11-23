
"use client";

import { CalendarDays, CheckSquare2 } from "lucide-react";
import type { AgendaItem } from "../../agenda/types";

interface DayAgendaProps {
  selectedDate: string;
  items: AgendaItem[];
}

function formatTime(date: Date): string {
  return new Intl.DateTimeFormat("zh-CN", {
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).format(date);
}

function getVisibleTimeRange(
  item: AgendaItem,
  selectedDate: string,
): string {
  const dayStart = new Date(`${selectedDate}T00:00:00`);
  const dayEnd = new Date(dayStart);
  dayEnd.setDate(dayEnd.getDate() + 1);

  // 截取该日程落在选中日期内的部分
  const visibleStart = new Date(
    Math.max(new Date(item.startAt).getTime(), dayStart.getTime()),
  );

  const visibleEndMs = Math.min(
    new Date(item.endAt).getTime(),
    dayEnd.getTime(),
  );

  const endLabel =
    visibleEndMs === dayEnd.getTime()
      ? "24:00"
      : formatTime(new Date(visibleEndMs));

  return `${formatTime(visibleStart)} – ${endLabel}`;
}

export default function DayAgenda({
  selectedDate,
  items,
}: DayAgendaProps) {
  return (
    <section className="flex min-h-0 flex-col rounded-2xl dw-glass-panel p-4">
      <header className="mb-5 flex items-center justify-between">
        <div>
          <h3 className="text-base font-semibold text-zinc-900">
            当日安排
          </h3>
          <p className="mt-1 text-xs text-zinc-500">
            {selectedDate}
          </p>
        </div>

        <span className="text-xs text-zinc-500">
          共 {items.length} 项
        </span>
      </header>

      {items.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center gap-2 py-8">
          <CalendarDays size={28} className="text-zinc-300" />
          <p className="text-sm font-medium text-zinc-700">
            这一天暂无安排
          </p>
          <p className="text-xs text-zinc-400">
            可以创建任务，并安排到这一天
          </p>
        </div>
      ) : (
        <div className="space-y-2">
          {items.map((item) => {
            const isTask = item.type === "task_block";
            const timeRange = getVisibleTimeRange(
              item,
              selectedDate,
            );

            return (
              <article
                key={`${item.type}-${item.id}`}
                className="
                  dw-glass-nav
                  flex items-start gap-3 rounded-xl
                  border px-3 py-2.5
                  transition-colors
                "
              >
                <div className="mt-0.5 shrink-0 text-zinc-500">
                  {isTask ? (
                    <CheckSquare2 size={18} />
                  ) : (
                    <CalendarDays size={18} />
                  )}
                </div>

                <div className="min-w-0 flex-1 space-y-1">
                  <p className="truncate text-sm font-medium text-zinc-900">
                    {item.title}
                  </p>

                  <p className="text-xs text-zinc-500">
                    {timeRange}
                    {" · "}
                    {isTask ? "任务安排" : "日历事件"}
                  </p>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
