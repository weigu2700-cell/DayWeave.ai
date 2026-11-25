"use client";

import { useEffect, useState } from "react";
import { toast } from "sonner";
import { notifyBusinessChanged } from "@/features/agenda/utils/business-events";
import { TaskCreateDialog } from "@/features/scheduling/components/TaskCreateDialog";
import TaskWorkspace from "@/features/scheduling/components/TaskWorkspace";
import WeeklyAgenda from "@/features/scheduling/components/WeeklyAgenda";
import { toDateKey } from "@/features/scheduling/utils/calendar-date";

const dateLabel = new Intl.DateTimeFormat("zh-CN", { month: "long", day: "numeric", weekday: "long" });

export default function WorkspaceHome() {
  const [today, setToday] = useState("");
  const [selection, setSelection] = useState<{ day: string; blockId: string }>();
  const [selectedDate, setSelectedDate] = useState<string>();
  useEffect(() => {
    const timer = setTimeout(() => setToday(dateLabel.format(new Date())), 0);
    return () => clearTimeout(timer);
  }, []);
  return (
    <article className="dw-page">
      <header className="dw-page-header dw-today-header">
        <div>
          <p className="dw-date-label">{today || " "}</p>
          <h1>我的一天</h1>
        </div>
        <TaskCreateDialog
          onCreated={(task) => {
            notifyBusinessChanged();
            toast.success("任务已创建", { description: task.title });
          }}
        />
      </header>
      <div className="dw-home-grid">
        <WeeklyAgenda key={selection?.blockId} initialDate={selection?.day} onDateChange={setSelectedDate} />
        <aside id="inbox" aria-label="待安排任务">
          <TaskWorkspace
            compact
            scheduleDate={selectedDate}
            onScheduled={(block) => {
              setSelection({ day: toDateKey(new Date(block.start_at)), blockId: block.id });
            }}
          />
        </aside>
      </div>
    </article>
  );
}
