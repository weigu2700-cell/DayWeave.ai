"use client";

import Link from "next/link";
import { ArrowDown, MessageCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { TaskCreateDialog } from "@/features/tasks/components/task-create-dialog";
import TaskInbox from "@/features/tasks/components/task-inbox";
import type { TaskListItem } from "@/features/tasks/types";
import TaskPlanningDialog from "../../_components/task-planning-dialog";
import WorkspaceAgenda from "../../_components/workspace-agenda";
import { toDateKey } from "@/lib/datetime";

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
      <header className="dw-page-header dw-today-header max-[390px]:flex-wrap">
        <div>
          <p className="dw-date-label">{today || " "}</p>
          <h1>我的一天</h1>
        </div>
        <div className="flex items-center gap-2 max-[390px]:flex-wrap">
          <Link
            href={selectedDate ? `/chat?date=${selectedDate}` : "/chat"}
            className="inline-flex min-h-11 items-center gap-1.5 rounded-(--dw-control-radius) px-2.5 text-[13px] font-semibold whitespace-nowrap text-(--dw-primary) hover:bg-(--dw-action-soft) focus-visible:outline-2 focus-visible:outline-offset-3 focus-visible:outline-(--dw-focus)"
          >
            <MessageCircle size={16} aria-hidden="true" /> 问小谱
          </Link>
          <a
            className="hidden min-h-11 items-center gap-1 rounded-(--dw-control-radius) px-2 text-[13px] font-semibold whitespace-nowrap text-(--dw-primary) focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-(--dw-focus) max-[1080px]:inline-flex"
            href="#inbox"
          >
            待安排 <ArrowDown size={15} aria-hidden="true" />
          </a>
          <TaskCreateDialog />
        </div>
      </header>
      <div className="dw-home-grid">
        <WorkspaceAgenda key={selection?.blockId} initialDate={selection?.day} onDateChange={setSelectedDate} />
        <aside id="inbox" aria-label="待安排任务" tabIndex={-1}>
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
