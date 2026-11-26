"use client";

import { useEffect, useState } from "react";
import { TaskCreateDialog } from "@/presentation/tasks/task-create-dialog";
import TaskInbox from "@/presentation/tasks/task-inbox";
import type { TaskListItem } from "@/data-access/tasks/types";
import TaskPlanningDialog from "../workspace/task-planning-dialog";
import WorkspaceAgenda from "../workspace/workspace-agenda";
import { toDateKey } from "@/presentation/shared/date";

const dateLabel = new Intl.DateTimeFormat("zh-CN", { month: "long", day: "numeric", weekday: "long" });

export default function TodayView() {
  const [today, setToday] = useState("");
  const [selection, setSelection] = useState<{ day: string; blockId: string }>();
  const [selectedDate, setSelectedDate] = useState<string>();
  const [scheduling, setScheduling] = useState<TaskListItem | null>(null);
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
        <TaskCreateDialog />
      </header>
      <div className="dw-home-grid">
        <WorkspaceAgenda key={selection?.blockId} initialDate={selection?.day} onDateChange={setSelectedDate} />
        <aside id="inbox" aria-label="待安排任务">
          <TaskInbox onSchedule={setScheduling} />
        </aside>
      </div>
      {scheduling && (
        <TaskPlanningDialog
          selection={{ kind: "new", task: scheduling }}
          initialDate={selectedDate}
          onClose={() => setScheduling(null)}
          onScheduled={(block) => {
            setSelection({ day: toDateKey(new Date(block.start_at)), blockId: block.id });
          }}
        />
      )}
    </article>
  );
}
