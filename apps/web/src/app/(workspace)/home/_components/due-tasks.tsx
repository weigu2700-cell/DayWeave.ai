"use client";

import Link from "next/link";
import { ArrowRight, Clock3 } from "lucide-react";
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

export default function DueTasks() {
  const { tasks, hasData, loading, error, reload } = useTasks();
  const [now, setNow] = useState<number>();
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

  const dueIds = new Set(due.map((task) => task.id));
  const unscheduled = tasks.filter((task) => isUnscheduledTask(task) && !dueIds.has(task.id));

  return (
    <section className="dw-today-attention dw-glass-panel" aria-labelledby="due-tasks-title">
      <header className="dw-today-attention-header">
        <h2 id="due-tasks-title">临期任务</h2>
        <Clock3 size={20} aria-hidden="true" />
      </header>
      <p className="dw-today-attention-copy">已逾期或今天截止的未完成任务。</p>
      {!hasData || now === undefined ? (
        <div className="dw-today-attention-state">
          <DataState loading={loading || now === undefined} error={error} onRetry={reload} />
        </div>
      ) : due.length === 0 ? (
        <p className="dw-today-attention-empty">今天没有需要关注的截止任务。</p>
      ) : (
        <ul className="dw-today-due-list">
          {due.map((task) => {
            const deadline = taskDeadline(task);
            return (
              <li key={task.id}>
                <button
                  className="dw-due-details"
                  type="button"
                  aria-label={`编辑任务：${task.title}`}
                  onClick={() => setEditing(task.id)}
                >
                  <span>{task.title}</span>
                  <small data-overdue={deadline < (now ?? 0)}>
                    {deadline < (now ?? 0) ? "已逾期" : `今天 ${timeLabel.format(deadline)} 截止`}
                    {!task.scheduled_block_id ? " · 未安排" : ""}
                  </small>
                </button>
                {isUnscheduledTask(task) && deadline > (now ?? 0) && (
                  <ScheduleTaskButton title={task.title} onClick={() => setPlanning(task)} />
                )}
              </li>
            );
          })}
        </ul>
      )}
      {hasData && unscheduled.length > 0 && (
        <section className="dw-unscheduled" aria-labelledby="unscheduled-title">
          <h2 id="unscheduled-title">
            待安排 <small>{unscheduled.length} 项</small>
          </h2>
          <ul>
            {unscheduled.slice(0, 3).map((task) => (
              <li key={task.id}>
                <div>
                  <strong>{task.title}</strong>
                  <small>{task.estimated_minutes} 分钟</small>
                </div>
                <ScheduleTaskButton title={task.title} onClick={() => setPlanning(task)} />
              </li>
            ))}
          </ul>
        </section>
      )}
      {planning && <TaskPlanningDialog selection={{ kind: "new", task: planning }} onClose={() => setPlanning(null)} />}
      <Link className="dw-today-attention-link" href="/tasks">
        查看全部任务 <ArrowRight size={15} aria-hidden="true" />
      </Link>
      {editing && <TaskEditDialog key={editing} taskId={editing} onClose={() => setEditing(null)} />}
    </section>
  );
}
