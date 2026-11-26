"use client";

import { useState } from "react";
import { ArrowUpRight, Search } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/presentation/components/ui/button";
import { Card, CardContent } from "@/presentation/components/ui/card";
import DataState from "@/presentation/components/ui/data-state";
import { Input } from "@/presentation/components/ui/input";
import { NativeSelect } from "@/presentation/components/ui/native-select";
import { patchTaskStatus } from "@/data-access/tasks/tasks-api";
import { TaskCreateDialog } from "@/presentation/tasks/task-create-dialog";
import TaskEditDialog from "@/presentation/tasks/task-edit-dialog";
import TaskPriorityBadge from "@/presentation/tasks/task-priority-badge";
import TaskTimeRange from "@/presentation/tasks/task-time-range";
import { ScheduleTaskButton, TaskTitle } from "@/presentation/tasks/task-row-actions";
import { useTasks } from "@/presentation/tasks/hooks/use-tasks";
import type { TaskListItem, TaskStatusUpdate } from "@/data-access/tasks/types";
import { isActiveTask, isUnscheduledTask, taskDeadline } from "@/presentation/tasks/utils/task-list";
import { notifyBusinessChanged } from "@/presentation/hooks/planning-refresh";
import { requestErrorMessage } from "@/presentation/shared/request-error-message";
import TaskPlanningDialog, { type TaskPlanningSelection } from "../workspace/task-planning-dialog";

const statuses: Record<string, string> = {
  pending: "待处理",
  in_progress: "进行中",
  completed: "已完成",
  cancelled: "已取消",
};

export default function TasksView() {
  return (
    <section className="dw-page">
      <header className="dw-page-header">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">任务管理</h1>
          <p className="mt-2 text-sm text-zinc-600">管理任务、状态和排程。</p>
        </div>
        <TaskCreateDialog />
      </header>
      <TaskList />
    </section>
  );
}

function TaskList() {
  const { tasks, hasData, loading, error, reload } = useTasks();
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [sort, setSort] = useState("recent");
  const [editing, setEditing] = useState<string | null>(null);
  const [planning, setPlanning] = useState<TaskPlanningSelection | null>(null);
  const [pending, setPending] = useState<string | null>(null);
  const [confirmCancel, setConfirmCancel] = useState<string | null>(null);
  const search = query.trim().toLocaleLowerCase();
  const visible = tasks
    .filter(
      (task) =>
        (!search || (task.title + " " + (task.description ?? "")).toLocaleLowerCase().includes(search)) &&
        (!status || (status === "unscheduled" ? isUnscheduledTask(task) : task.status === status)),
    )
    .toSorted((a, b) => {
      if (sort === "priority") return b.priority - a.priority;
      if (sort === "deadline") return taskDeadline(a) - taskDeadline(b) || 0;
      return Date.parse(b.created_at) - Date.parse(a.created_at);
    });

  async function changeStatus(task: TaskListItem, next: TaskStatusUpdate) {
    if (pending) return;
    setPending(task.id);
    try {
      await patchTaskStatus(task.id, next);
      setConfirmCancel(null);
      notifyBusinessChanged();
      toast.success("任务状态已更新");
    } catch (err) {
      toast.error(requestErrorMessage(err));
    } finally {
      setPending(null);
    }
  }

  return (
    <Card className="dw-glass-panel gap-0 py-0">
      <CardContent className="px-0">
        <div className="flex flex-wrap items-center gap-2 border-b border-zinc-100 px-4 py-3">
          <div className="relative min-w-48 flex-1">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 size-3.5 -translate-y-1/2 text-zinc-500"
              aria-hidden="true"
            />
            <Input
              className="h-9 pl-8"
              aria-label="搜索任务"
              placeholder="搜索任务名称或描述"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
          </div>
          <NativeSelect aria-label="筛选任务状态" value={status} onChange={(event) => setStatus(event.target.value)}>
            <option value="">全部状态</option>
            <option value="unscheduled">待安排</option>
            {Object.entries(statuses).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </NativeSelect>
          <NativeSelect aria-label="排序任务" value={sort} onChange={(event) => setSort(event.target.value)}>
            <option value="recent">最近创建</option>
            <option value="priority">优先级从高到低</option>
            <option value="deadline">截止时间从早到晚</option>
          </NativeSelect>
        </div>
        {(!hasData || !visible.length) && (
          <div className="p-4">
            <DataState
              loading={loading}
              error={error}
              onRetry={reload}
              empty={!visible.length}
              emptyText="没有符合条件的任务"
            />
          </div>
        )}
        {hasData && visible.length > 0 && (
          <div className="overflow-x-auto">
            <div className="dw-task-table-row dw-list-heading bg-zinc-50" aria-hidden="true">
              <span>任务</span>
              <span>优先级</span>
              <span>状态</span>
              <span>排程</span>
              <span>操作</span>
            </div>
            <ul>
              {visible.map((task) => {
                const active = isActiveTask(task);
                const scheduleId = task.scheduled_block_id;
                const scheduleAction =
                  active &&
                  (scheduleId ? (
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => setPlanning({ kind: "existing", id: scheduleId, title: task.title })}
                    >
                      查看排程
                      <ArrowUpRight aria-hidden="true" />
                    </Button>
                  ) : (
                    <ScheduleTaskButton title={task.title} onClick={() => setPlanning({ kind: "new", task })} />
                  ));
                return (
                  <li key={task.id} className="dw-task-table-row">
                    <div className="min-w-0">
                      <TaskTitle title={task.title} onClick={() => setEditing(task.id)} />
                      <p className="mt-1 text-xs text-zinc-500">{task.estimated_minutes} 分钟</p>
                      <TaskTimeRange task={task} />
                    </div>
                    <span>
                      <TaskPriorityBadge priority={task.priority} />
                    </span>
                    <span>
                      <span
                        className="dw-task-status rounded-full px-2 py-1 text-xs whitespace-nowrap"
                        data-status={task.status}
                      >
                        {statuses[task.status]}
                      </span>
                    </span>
                    <span>{scheduleAction || <span className="text-xs text-zinc-500">—</span>}</span>
                    <div className="flex flex-wrap gap-1">
                      {active && (
                        <>
                          {task.status === "pending" && (
                            <Button
                              type="button"
                              variant="ghost"
                              size="sm"
                              disabled={!!pending}
                              onClick={() => void changeStatus(task, "in_progress")}
                            >
                              开始
                            </Button>
                          )}
                          <Button
                            type="button"
                            variant="ghost"
                            size="sm"
                            disabled={!!pending}
                            onClick={() => void changeStatus(task, "completed")}
                          >
                            完成
                          </Button>
                          <Button
                            type="button"
                            variant="ghost"
                            size="sm"
                            disabled={!!pending}
                            onClick={() => setConfirmCancel(task.id)}
                          >
                            取消任务
                          </Button>
                        </>
                      )}
                    </div>
                    {confirmCancel === task.id && (
                      <div className="col-span-full mt-2 flex flex-wrap items-center gap-2 rounded-lg bg-zinc-50 p-3 text-sm">
                        <span>取消后，该任务及其安排将从日历中隐藏。</span>
                        <Button
                          type="button"
                          variant="secondary"
                          size="sm"
                          disabled={!!pending}
                          onClick={() => setConfirmCancel(null)}
                        >
                          保留任务
                        </Button>
                        <Button
                          type="button"
                          variant="destructive"
                          size="sm"
                          disabled={!!pending}
                          onClick={() => void changeStatus(task, "cancelled")}
                        >
                          确认取消任务
                        </Button>
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          </div>
        )}
      </CardContent>
      {editing && <TaskEditDialog key={editing} taskId={editing} onClose={() => setEditing(null)} />}
      {planning && <TaskPlanningDialog selection={planning} onClose={() => setPlanning(null)} />}
    </Card>
  );
}
