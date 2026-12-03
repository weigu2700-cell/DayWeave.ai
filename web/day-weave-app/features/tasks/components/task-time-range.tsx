import { CalendarRange } from "lucide-react";

import type { TaskResponse } from "@/features/tasks/types";

const timeFormatter = new Intl.DateTimeFormat("zh-CN", {
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

function TimeValue({ value, empty }: { value: string | null; empty: string }) {
  if (!value) return <span>{empty}</span>;

  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return <span>时间格式异常</span>;

  return (
    <time dateTime={value} className="dw-task-range-value whitespace-nowrap" title={timeFormatter.format(date)}>
      {timeFormatter.format(date)}
    </time>
  );
}

export default function TaskTimeRange({ task }: { task: TaskResponse }) {
  return (
    <div className="mt-2 flex items-start gap-1.5 text-xs leading-5 text-muted-foreground" aria-label="任务时间区间">
      <CalendarRange className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
      {task.earliest_start_at || task.deadline_at ? (
        <p className="flex min-w-0 flex-wrap items-baseline gap-x-1">
          <span>
            <span className="sr-only">最早开始：</span>
            <TimeValue value={task.earliest_start_at} empty="开始不限" />
          </span>
          <span aria-hidden="true">→</span>
          <span>
            <span className="sr-only">截止时间：</span>
            <TimeValue value={task.deadline_at} empty="未设截止" />
          </span>
        </p>
      ) : (
        <p>未设置时间区间</p>
      )}
    </div>
  );
}
