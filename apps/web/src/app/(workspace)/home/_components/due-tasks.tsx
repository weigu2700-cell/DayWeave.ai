"use client";

import Link from "next/link";
import { ArrowRight, Clock3 } from "lucide-react";
import { useEffect, useState } from "react";
import DataState from "@/components/ui/data-state";
import TaskEditDialog from "@/features/tasks/components/task-edit-dialog";
import { useTasks } from "@/features/tasks/hooks/use-tasks";
import { taskDeadline } from "@/features/tasks/utils";
import { tasksDueByEndOfDay } from "./due-tasks-utils";

const timeLabel = new Intl.DateTimeFormat("zh-CN", { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });

export default function DueTasks() {
  const { tasks, hasData, loading, error, reload } = useTasks();
  const [now, setNow] = useState<number>();
  const [editing, setEditing] = useState<string | null>(null);
  useEffect(() => {
    const update = () => setNow(Date.now());
    const initial = setTimeout(update, 0);
    const timer = setInterval(update, 60_000);
    return () => { clearTimeout(initial); clearInterval(timer); };
  }, []);
  const due = now === undefined ? [] : tasksDueByEndOfDay(tasks, now);

  return (
    <section className="dw-today-attention dw-glass-panel" aria-labelledby="due-tasks-title">
      <header className="dw-today-attention-header">
        <div><p>留意截止时间</p><h2 id="due-tasks-title">需要关注</h2></div>
        <Clock3 size={20} aria-hidden="true" />
      </header>
      <p className="dw-today-attention-copy">已逾期或今天截止的未完成任务。</p>
      {(!hasData || now === undefined) ? (
        <div className="dw-today-attention-state"><DataState loading={loading || now === undefined} error={error} onRetry={reload} /></div>
      ) : due.length === 0 ? (
        <p className="dw-today-attention-empty">今天没有需要关注的截止任务。</p>
      ) : (
        <ul className="dw-today-due-list">
          {due.map((task) => {
            const deadline = taskDeadline(task);
            return <li key={task.id}>
              <button type="button" onClick={() => setEditing(task.id)}>
                <span>{task.title}</span>
                <small>{deadline < (now ?? 0) ? "已逾期" : `今天 ${timeLabel.format(deadline)} 截止`}{!task.scheduled_block_id ? " · 未安排" : ""}</small>
              </button>
            </li>;
          })}
        </ul>
      )}
      <Link className="dw-today-attention-link" href="/tasks">查看全部任务 <ArrowRight size={15} aria-hidden="true" /></Link>
      {editing && <TaskEditDialog key={editing} taskId={editing} onClose={() => setEditing(null)} />}
    </section>
  );
}
