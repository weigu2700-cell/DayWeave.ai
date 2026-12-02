"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowUpRight, Inbox, Plus } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import DataState from "@/components/ui/data-state";
import { Input } from "@/components/ui/input";
import { notifyBusinessChanged } from "@/hooks/planning-refresh";
import { toDateKey } from "@/lib/datetime";
import { useTaskCreation, creationFailureMessage } from "../hooks/use-task-creation";
import { schedulingMessage } from "../utils/scheduling-message";
import { useTasks } from "../hooks/use-tasks";
import type { TaskListItem } from "@/features/tasks/types";
import { isUnscheduledTask, taskDeadline } from "../utils/task-list";
import TaskEditDialog from "./task-edit-dialog";
import { ScheduleTaskButton, TaskTitle } from "./task-row-actions";

export default function TaskInbox({ onSchedule }: { onSchedule: (task: TaskListItem) => void }) {
  const { tasks, hasData, loading, error, reload } = useTasks();
  const [editing, setEditing] = useState<string | null>(null);
  const [clock, setClock] = useState<number>();
  useEffect(() => {
    const update = () => setClock(Date.now());
    const initial = setTimeout(update, 0);
    const minute = setInterval(update, 60_000);
    return () => {
      clearTimeout(initial);
      clearInterval(minute);
    };
  }, []);
  const [shown, setShown] = useState(5);
  const [capture, setCapture] = useState("");
  const [capturing, setCapturing] = useState(false);
  const capturePending = useRef(false);
  const createTask = useTaskCreation();
  const [captureError, setCaptureError] = useState("");

  const awaiting = tasks
    .filter(isUnscheduledTask)
    .toSorted(
      (a, b) =>
        taskDeadline(a) - taskDeadline(b) ||
        b.priority - a.priority ||
        Date.parse(b.created_at) - Date.parse(a.created_at),
    );
  const today = clock === undefined ? "" : toDateKey(new Date(clock));
  const visible = awaiting.slice(0, shown);

  async function quickAdd() {
    const title = capture.trim();
    if (!title || capturePending.current) return;
    capturePending.current = true;
    setCapturing(true);
    setCaptureError("");
    try {
      const { scheduling } = await createTask({ title, estimated_minutes: 60 });
      setCapture("");
      notifyBusinessChanged();
      toast.success("任务已创建", { description: schedulingMessage(scheduling) });
    } catch (error) {
      setCaptureError(creationFailureMessage(error));
    } finally {
      capturePending.current = false;
      setCapturing(false);
    }
  }

  return (
    <Card className="dw-glass-panel gap-0 py-0">
      <CardHeader className="border-b border-zinc-100 px-4 py-3">
        <CardTitle className="dw-inbox-header">
          <h2 className="dw-inbox-heading">
            <Inbox size={17} strokeWidth={1.7} aria-hidden="true" />
            待安排
          </h2>
          {hasData && (
            <span className="dw-inbox-count" aria-label={`${awaiting.length} 项待安排`}>
              {awaiting.length} 项
            </span>
          )}
          <Link href="/tasks" className="dw-inbox-link">
            全部任务 <ArrowUpRight className="inline-block align-[-2px]" size={12} aria-hidden="true" />
          </Link>
        </CardTitle>
      </CardHeader>
      <CardContent className="px-0">
        <form
          className="dw-capture"
          aria-label="快速记任务"
          aria-busy={capturing}
          onSubmit={(event) => {
            event.preventDefault();
            void quickAdd();
          }}
        >
          <Input
            aria-label="快速记任务"
            placeholder="记一件待办…"
            maxLength={200}
            value={capture}
            disabled={capturing}
            onChange={(event) => {
              setCapture(event.target.value);
              setCaptureError("");
            }}
          />
          <Button
            type="submit"
            variant="secondary"
            className="h-10 px-3"
            aria-label="添加到待安排"
            disabled={capturing || !capture.trim()}
          >
            {capturing ? (
              "添加中"
            ) : (
              <>
                <Plus aria-hidden="true" />
                记下
              </>
            )}
          </Button>
        </form>
        {captureError && (
          <p role="alert" className="dw-capture-error">
            {captureError}
          </p>
        )}
        {(!hasData || !visible.length) && (
          <div className="p-4">
            <DataState
              loading={loading}
              error={error}
              onRetry={reload}
              empty={!visible.length}
              emptyText="暂无待安排任务"
            />
          </div>
        )}
        {hasData && visible.length > 0 && (
          <div>
            <ul className="pt-2">
              {visible.map((task) => {
                const due = task.deadline_at ? new Date(task.deadline_at) : null;
                const dueDay = due && toDateKey(due);
                return (
                  <li key={task.id} className="dw-agenda-row px-4 py-3">
                    <div className="flex items-center justify-between gap-3">
                      <TaskTitle title={task.title} onClick={() => setEditing(task.id)} />
                      <ScheduleTaskButton title={task.title} onClick={() => onSchedule(task)} />
                    </div>
                    <p className="dw-inbox-meta mt-0.5" data-urgent={!!dueDay && dueDay <= today}>
                      {task.estimated_minutes} 分钟
                      {due && (
                        <>
                          {" "}
                          ·{" "}
                          {clock !== undefined && due.getTime() < clock
                            ? "已逾期"
                            : dueDay === today
                              ? "今天到期"
                              : `${due.getMonth() + 1}/${due.getDate()} 截止`}
                        </>
                      )}
                    </p>
                  </li>
                );
              })}
            </ul>
          </div>
        )}
        {hasData && awaiting.length > shown && (
          <button
            type="button"
            onClick={() => setShown((count) => count + 5)}
            className="block w-full border-t px-4 py-3 text-center text-xs text-[var(--dw-primary)] hover:underline"
          >
            显示更多 · 还有 {awaiting.length - shown} 项
          </button>
        )}
      </CardContent>
      {editing && <TaskEditDialog key={editing} taskId={editing} onClose={() => setEditing(null)} />}
    </Card>
  );
}
