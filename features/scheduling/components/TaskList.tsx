"use client";

import { useEffect, useRef, useState } from "react";
import { Clock3, ListChecks } from "lucide-react";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import TaskTimeRange from "./TaskTimeRange";
import { getListTasks } from "@/features/scheduling/api/scheduling-api";
import type { TaskResponse } from "@/features/scheduling/types";

interface TaskListProps {
  latestTask: TaskResponse | null;
}

const statusLabels = new Map([
  ["pending", "待处理"],
  ["in_progress", "进行中"],
  ["completed", "已完成"],
  ["cancelled", "已取消"],
]);

const priorityLabels = new Map([
  [1, "低优先级"],
  [2, "普通优先级"],
  [3, "高优先级"],
]);

function mergeTasks(preferred: TaskResponse[], incoming: TaskResponse[]) {
  const seen = new Set<string>();
  return [...preferred, ...incoming].filter((task) => {
    if (seen.has(task.id)) return false;
    seen.add(task.id);
    return true;
  });
}

export default function TaskList({ latestTask }: TaskListProps) {
  const [tasks, setTasks] = useState<TaskResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let cancelled = false;

    async function getListTask() {
      try {
        const responses = await getListTasks();
        // A slow initial response must preserve tasks created while loading.
        if (!cancelled) {
          const recent = [...responses].sort(
            (a, b) => (Date.parse(b.created_at) || 0) - (Date.parse(a.created_at) || 0),
          );
          setTasks((current) => mergeTasks(current, recent));
        }
      } catch (e) {
        console.error("获取任务列表失败", e);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    void getListTask();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!latestTask) return;
    setTasks((current) => mergeTasks([latestTask], current));
    if (scrollRef.current) scrollRef.current.scrollTop = 0;
  }, [latestTask]);

  return (
    <Card className="dw-glass-panel h-full min-h-0 gap-3 rounded-[28px]">
      <CardHeader className="shrink-0">
        <CardTitle className="flex items-center gap-2 text-base text-zinc-800">
          <ListChecks className="size-4 dw-text-accent" />
          最近创建
        </CardTitle>
      </CardHeader>

      <CardContent className="min-h-0 flex-1">
        <div
          ref={scrollRef}
          role="region"
          aria-label="最近创建任务列表"
          tabIndex={0}
          className="dw-recent-scroll h-full min-h-0 overflow-x-hidden overflow-y-auto overscroll-contain rounded-3xl focus-visible:outline-2 focus-visible:outline-offset-2 dw-theme-focus"
        >
          {loading && tasks.length === 0 ? (
            <div className="space-y-3 py-2" role="status" aria-label="加载任务列表">
              <Skeleton className="dw-glass-skeleton h-4 w-3/4" />
              <Skeleton className="dw-glass-skeleton h-4 w-1/2" />
              <span className="sr-only">加载中...</span>
            </div>
          ) : tasks.length === 0 ? (
            <div className="dw-glass-empty flex min-h-40 flex-col items-center justify-center gap-3 rounded-3xl border border-dashed px-4 text-center">
              <ListChecks className="size-7 text-zinc-300" />
              <p className="text-sm text-zinc-500">没有任务</p>
              <p className="text-xs leading-6 text-zinc-500">
                创建第一件小事，安排会从这里开始。
              </p>
            </div>
          ) : (
            <ul className="space-y-2 p-0.5">
              {tasks.map((task) => (
                <li key={task.id} className="dw-glass-inset dw-glass-selected rounded-3xl px-3 py-3">
                  <div className="flex items-center gap-2">
                    <p className="min-w-0 flex-1 truncate text-sm font-medium leading-5 text-zinc-900" title={task.title}>
                      {task.title}
                    </p>
                    <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-white/50 px-2 py-0.5 text-xs text-zinc-600" aria-label={`预计用时 ${task.estimated_minutes} 分钟`}>
                      <Clock3 className="size-3" aria-hidden="true" />
                      {task.estimated_minutes} 分钟
                    </span>
                  </div>
                  <TaskTimeRange task={task} />
                  <div className="mt-2 flex flex-wrap items-center gap-1.5 text-xs leading-5">
                    <span className="rounded-full bg-white/40 px-2 text-zinc-600">
                      {priorityLabels.get(task.priority) ?? "未知优先级"}
                    </span>
                    <span className="dw-task-status rounded-full px-2" data-status={task.status}>
                      {statusLabels.get(task.status) ?? "未知状态"}
                    </span>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
