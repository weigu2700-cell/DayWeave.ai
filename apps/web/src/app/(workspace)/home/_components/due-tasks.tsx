"use client";

import Link from "next/link";
import { ArrowUpRight, CheckCheck, ClipboardList, Timer } from "lucide-react";
import { useEffect, useState } from "react";
import DataState from "@/components/ui/data-state";
import TaskEditDialog from "@/features/tasks/components/task-edit-dialog";
import { useTasks } from "@/features/tasks/hooks/use-tasks";
import { isUnscheduledTask, taskDeadline } from "@/features/tasks/utils";
import type { TaskListItem } from "@/features/tasks/types";
import { ScheduleTaskButton } from "@/features/tasks/components/task-row-actions";
import TaskPlanningDialog from "../../_components/task-planning-dialog";
import { tasksDueByEndOfDay } from "./due-tasks-utils";

const timeLabel = new Intl.DateTimeFormat("zh-CN", { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
type TaskView = "due" | "unscheduled";

export default function DueTasks() {
  const { tasks, hasData, loading, error, reload } = useTasks();
  const [now, setNow] = useState<number>();
  const [choice, setChoice] = useState<TaskView>();
  const [editing, setEditing] = useState<string | null>(null);
  const [planning, setPlanning] = useState<TaskListItem | null>(null);
  useEffect(() => {
    const update = () => setNow(Date.now());
    const initial = setTimeout(update, 0);
    const timer = setInterval(update, 60_000);
    return () => {
      clearTimeout(initial);
      clearInterval(timer);
    };
  }, []);
  const due = now === undefined ? [] : tasksDueByEndOfDay(tasks, now);
  const unscheduled = tasks.filter(isUnscheduledTask);
  const view = choice ?? (due.length ? "due" : "unscheduled");
  const visible = view === "due" ? due : unscheduled;
  const ready = hasData && now !== undefined;
  const [expandedView, setExpandedView] = useState<TaskView>();
  const rows = expandedView === view ? visible : visible.slice(0, 5);
  return (
    <section className="task-tray" aria-labelledby="task-tray-title">
      <header>
        <h2 id="task-tray-title">任务清单</h2>
        <Link aria-label="查看全部任务" href="/tasks">
          <ArrowUpRight size={18} aria-hidden="true" />
        </Link>
      </header>
      <div className="tray-switch" role="group" aria-label="任务筛选">
        <button type="button" aria-pressed={view === "due"} onClick={() => setChoice("due")}>
          临近截止 {ready && <span>{due.length}</span>}
        </button>
        <button type="button" aria-pressed={view === "unscheduled"} onClick={() => setChoice("unscheduled")}>
          待安排 {ready && <span>{unscheduled.length}</span>}
        </button>
      </div>
      {!ready ? (
        <div className="tray-state">
          <DataState loading={loading || now === undefined} error={error} onRetry={reload} />
        </div>
      ) : rows.length ? (
        <ul className="tray-tasks">
          {rows.map((task) => {
            const deadline = taskDeadline(task);
            const overdue = deadline < now;
            return (
              <li key={task.id}>
                <button
                  type="button"
                  className="tray-detail"
                  onClick={() => setEditing(task.id)}
                  aria-label={`编辑任务：${task.title}`}
                >
                  <strong>{task.title}</strong>
                  <small>
                    <Timer size={13} aria-hidden="true" />
                    {task.estimated_minutes} 分钟
                    {(view === "due" || overdue) && (
                      <em data-overdue={overdue}>{overdue ? "已逾期" : `${timeLabel.format(deadline)} 截止`}</em>
                    )}
                  </small>
                </button>
                {isUnscheduledTask(task) && !overdue && (
                  <ScheduleTaskButton title={task.title} onClick={() => setPlanning(task)} />
                )}
              </li>
            );
          })}
        </ul>
      ) : (
        <div className="tray-state">
          {view === "due" ? <CheckCheck aria-hidden="true" /> : <ClipboardList aria-hidden="true" />}
          <p>{view === "due" ? "没有逾期或今天截止的任务" : "没有待安排的任务"}</p>
        </div>
      )}
      {ready && visible.length > 5 && (
        <button
          type="button"
          className="tray-more"
          onClick={() => setExpandedView(expandedView === view ? undefined : view)}
        >
          {expandedView === view ? "收起" : `查看其余 ${visible.length - 5} 项`}
        </button>
      )}
      {planning && <TaskPlanningDialog selection={{ kind: "new", task: planning }} onClose={() => setPlanning(null)} />}
      {editing && <TaskEditDialog key={editing} taskId={editing} onClose={() => setEditing(null)} />}
    </section>
  );
}
