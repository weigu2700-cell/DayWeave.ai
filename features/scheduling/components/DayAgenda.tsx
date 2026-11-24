"use client";

import { CalendarDays, CheckSquare2, Circle, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { AgendaItem } from "../../agenda/types";

interface DayAgendaProps {
  selectedDate: string;
  items: AgendaItem[];
  pendingTaskIds?: Set<string>;
  onComplete?: (taskId: string) => void;
  onEdit?: (taskId: string) => void;
}

function formatTime(date: Date): string {
  return new Intl.DateTimeFormat("zh-CN", {
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).format(date);
}

function getVisibleTimeRange(item: AgendaItem, selectedDate: string): string {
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
  pendingTaskIds = new Set(),
  onComplete,
  onEdit,
}: DayAgendaProps) {
  return (
    <section className="flex min-h-0 flex-col rounded-2xl dw-glass-panel p-4">
      <header className="mb-5 flex items-center justify-between">
        <div>
          <h3 className="text-base font-semibold text-zinc-900">当日安排</h3>
          <p className="mt-1 text-xs text-zinc-500">{selectedDate}</p>
        </div>
        <span className="text-xs text-zinc-500">共 {items.length} 项</span>
      </header>

      {items.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center gap-2 py-8">
          <CalendarDays size={28} className="text-zinc-300" />
          <p className="text-sm font-medium text-zinc-700">这一天暂无安排</p>
          <p className="text-xs text-zinc-400">可以创建任务，并安排到这一天</p>
        </div>
      ) : (
        <div className="space-y-2">
          {items.map((item) => {
            const isTask = item.type === "task_block";
            const timeRange = getVisibleTimeRange(item, selectedDate);
            const isPending = !!item.taskId && pendingTaskIds.has(item.taskId);
            const isCompleted = item.taskStatus === "completed";

            return (
              <article
                key={`${item.type}-${item.id}`}
                className="dw-glass-nav flex items-start gap-3 rounded-xl border px-3 py-2.5 transition-colors"
              >
                {isTask && item.taskId ? <Button type="button" variant="ghost" size="icon" className="shrink-0 text-zinc-500" disabled={isPending || isCompleted || item.taskStatus === "cancelled"} aria-label={isCompleted ? `${item.title}已完成` : `完成任务：${item.title}`} onClick={() => onComplete?.(item.taskId!)}>
                  {isPending ? <Loader2 size={18} className="animate-spin motion-reduce:animate-none" /> : isCompleted ? <CheckSquare2 size={18} /> : <Circle size={18} />}
                </Button> : <CalendarDays size={18} className="mt-2 shrink-0 text-zinc-500" aria-hidden="true" />}


                <div className="min-w-0 flex-1 space-y-1">
                  {isTask && item.taskId && onEdit ? <button type="button" onClick={() => onEdit(item.taskId!)} className="block min-h-8 w-full truncate rounded text-left text-sm font-medium text-zinc-900 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2" aria-label={`查看或编辑任务：${item.title}`}>{item.title}</button> : <p className="truncate text-sm font-medium text-zinc-900">{item.title}</p>}
                  <p className="text-xs text-zinc-500">
                    {timeRange} · {isTask ? "任务安排" : "日历事件"}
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
