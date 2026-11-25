"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowUpRight, CalendarPlus, Inbox, Plus, Search } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";
import { notifyBusinessChanged, useBusinessRevision } from "@/features/agenda/utils/business-events";
import { planningError } from "@/features/agenda/api/planning-api";
import AgendaItemDialog from "@/features/agenda/components/AgendaItemDialog";
import { createTask, getListTasks, patchTaskStatus } from "../api/scheduling-api";
import type { TaskResponse, TaskListItem, TaskTimeBlockResponse, TaskStatusUpdate } from "../types";
import { toDateKey } from "../utils/calendar-date";
import ScheduleDialog from "./ScheduleDialog";
import TaskEditDialog from "./TaskEditDialog";
import TaskPriorityBadge from "./TaskPriorityBadge";
import TaskTimeRange from "./TaskTimeRange";
import DataState from "@/components/workspace/data-state";

const statuses: Record<string, string> = {
  pending: "待处理",
  in_progress: "进行中",
  completed: "已完成",
  cancelled: "已取消",
};

export default function TaskWorkspace({
  compact = false,
  onScheduled,
  scheduleDate,
}: {
  compact?: boolean;
  scheduleDate?: string;
  onScheduled?: (block: TaskTimeBlockResponse) => void;
}) {
  const revision = useBusinessRevision();
  const [data, setData] = useState<{ key: string; tasks?: TaskListItem[]; error?: string }>();
  const [retry, setRetry] = useState(0);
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
  const [captureError, setCaptureError] = useState("");
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [sort, setSort] = useState("recent");
  const [editing, setEditing] = useState<string | null>(null);
  const [scheduling, setScheduling] = useState<TaskResponse | null>(null);
  const [block, setBlock] = useState<{ id: string; title: string } | null>(null);
  const [pending, setPending] = useState<string | null>(null);
  const [confirmCancel, setConfirmCancel] = useState<string | null>(null);
  const key = revision + ":" + retry;
  useEffect(() => {
    let active = true;
    void getListTasks()
      .then((tasks) => {
        if (active) setData({ key, tasks });
      })
      .catch(() => {
        if (active) setData({ key, error: "任务加载失败" });
      });
    return () => {
      active = false;
    };
  }, [key]);

  const tasks = data?.tasks ?? [];
  const awaiting = tasks
    .filter((task) => isActive(task) && !task.scheduled_block_id)
    .toSorted(
      (a, b) =>
        deadline(a) - deadline(b) || b.priority - a.priority || Date.parse(b.created_at) - Date.parse(a.created_at),
    );
  const today = clock === undefined ? "" : toDateKey(new Date(clock));
  const search = query.trim().toLocaleLowerCase();
  const visible = compact
    ? awaiting.slice(0, shown)
    : tasks
        .filter(
          (task) =>
            (!search || (task.title + " " + (task.description ?? "")).toLocaleLowerCase().includes(search)) &&
            (!status ||
              (status === "unscheduled" ? isActive(task) && !task.scheduled_block_id : task.status === status)),
        )
        .toSorted((a, b) => {
          if (sort === "priority") return b.priority - a.priority;
          if (sort === "deadline")
            return (
              (a.deadline_at ? Date.parse(a.deadline_at) : Infinity) -
                (b.deadline_at ? Date.parse(b.deadline_at) : Infinity) || 0
            );
          return Date.parse(b.created_at) - Date.parse(a.created_at);
        });

  async function quickAdd() {
    const title = capture.trim();
    if (!title || capturePending.current) return;
    capturePending.current = true;
    setCapturing(true);
    setCaptureError("");
    try {
      await createTask({ title, estimated_minutes: 60 });
      setCapture("");
      notifyBusinessChanged();
      toast.success("已加入待安排");
    } catch (error) {
      setCaptureError(planningError(error));
    } finally {
      capturePending.current = false;
      setCapturing(false);
    }
  }

  async function changeStatus(task: TaskListItem, next: TaskStatusUpdate) {
    if (pending) return;
    setPending(task.id);
    try {
      await patchTaskStatus(task.id, next);
      setConfirmCancel(null);
      notifyBusinessChanged();
      toast.success("任务状态已更新");
    } catch (err) {
      toast.error(planningError(err));
    } finally {
      setPending(null);
    }
  }

  return (
    <Card className="dw-glass-panel gap-0 py-0">
      {compact && (
        <CardHeader className="border-b border-zinc-100 px-4 py-3">
          <CardTitle className="dw-inbox-header">
            <h2 className="dw-inbox-heading">
              <Inbox size={17} strokeWidth={1.7} aria-hidden="true" />
              待安排
            </h2>
            {data?.tasks && (
              <span className="dw-inbox-count" aria-label={`${awaiting.length} 项待安排`}>
                {awaiting.length} 项
              </span>
            )}
            <Link href="/tasks" className="dw-inbox-link">
              全部任务 <ArrowUpRight className="inline-block align-[-2px]" size={12} aria-hidden="true" />
            </Link>
          </CardTitle>
        </CardHeader>
      )}
      <CardContent className="px-0">
        {compact && (
          <>
            <form
              className="dw-capture"
              aria-label="快速记任务"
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
          </>
        )}
        {!compact && (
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
        )}
        {(!data || data.error || !visible.length) && (
          <div className="p-4">
            <DataState
              loading={!data || (!!data.error && data.key !== key)}
              error={data?.key === key ? data.error : undefined}
              onRetry={() => setRetry((value) => value + 1)}
              empty={!visible.length}
              emptyText={compact ? "暂无待安排任务" : "没有符合条件的任务"}
            />
          </div>
        )}
        {data && !data.error && visible.length > 0 && (
          <div className={compact ? "" : "overflow-x-auto"}>
            {!compact && (
              <div className="dw-task-table-row dw-list-heading bg-zinc-50" aria-hidden="true">
                <span>任务</span>
                <span>优先级</span>
                <span>状态</span>
                <span>排程</span>
                <span>操作</span>
              </div>
            )}
            <ul className={compact ? "pt-2" : undefined}>
              {visible.map((task) => {
                const active = isActive(task);
                const scheduleId = task.scheduled_block_id;
                const scheduleAction =
                  active &&
                  (scheduleId ? (
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => setBlock({ id: scheduleId, title: task.title })}
                    >
                      查看排程
                      <ArrowUpRight aria-hidden="true" />
                    </Button>
                  ) : (
                    <Button
                      type="button"
                      variant="secondary"
                      size="sm"
                      aria-label={`安排任务：${task.title}`}
                      onClick={() => setScheduling(task)}
                    >
                      <CalendarPlus aria-hidden="true" />
                      安排
                    </Button>
                  ));
                const title = (
                  <button
                    type="button"
                    className="block max-w-full truncate text-left text-sm font-semibold hover:underline"
                    onClick={() => setEditing(task.id)}
                    aria-label={`任务详情：${task.title}`}
                  >
                    {task.title}
                  </button>
                );
                const due = task.deadline_at ? new Date(task.deadline_at) : null;
                const dueDay = due && toDateKey(due);
                const statusText = (
                  <span
                    className="dw-task-status rounded-full px-2 py-1 text-xs whitespace-nowrap"
                    data-status={task.status}
                  >
                    {statuses[task.status]}
                  </span>
                );
                return (
                  <li key={task.id} className={compact ? "dw-agenda-row px-4 py-3" : "dw-task-table-row"}>
                    {compact ? (
                      <>
                        <div className="flex items-center justify-between gap-3">
                          {title}
                          {scheduleAction}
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
                      </>
                    ) : (
                      <>
                        <div className="min-w-0">
                          {title}
                          <p className="mt-1 text-xs text-zinc-500">{task.estimated_minutes} 分钟</p>
                          <TaskTimeRange task={task} />
                        </div>
                        <span>
                          <TaskPriorityBadge priority={task.priority} />
                        </span>
                        <span>{statusText}</span>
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
                      </>
                    )}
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
        {compact && !data?.error && awaiting.length > shown && (
          <button
            type="button"
            onClick={() => setShown((count) => count + 5)}
            className="block w-full border-t px-4 py-3 text-center text-xs text-[var(--dw-primary)] hover:underline"
          >
            显示更多 · 还有 {awaiting.length - shown} 项
          </button>
        )}
      </CardContent>
      {editing && (
        <TaskEditDialog
          key={editing}
          taskId={editing}
          onClose={() => setEditing(null)}
          onSaved={(_, result) => {
            setEditing(null);
            notifyBusinessChanged();
            toast.success(result?.schedule_invalidated ? "修改已保存，请重新安排任务" : "修改已保存");
          }}
        />
      )}
      {scheduling && (
        <ScheduleDialog
          task={scheduling}
          initialDate={scheduleDate}
          onClose={() => setScheduling(null)}
          onScheduled={(block) => {
            setScheduling(null);
            onScheduled?.(block);
            notifyBusinessChanged();
            toast.success("任务已安排", {
              description: `${toDateKey(new Date(block.start_at))} ${new Date(block.start_at).toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" })}`,
            });
          }}
        />
      )}
      {block && (
        <AgendaItemDialog kind="task-blocks" id={block.id} title={block.title} onClose={() => setBlock(null)} />
      )}
    </Card>
  );
}

function isActive(task: TaskResponse) {
  return task.status === "pending" || task.status === "in_progress";
}

function deadline(task: TaskResponse) {
  return task.deadline_at ? Date.parse(task.deadline_at) : Infinity;
}
