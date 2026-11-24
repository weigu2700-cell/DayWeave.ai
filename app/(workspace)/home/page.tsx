"use client";

import { useState } from "react";
import { CalendarDays, CloudSun, Leaf } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import ThemeSettings from "@/components/workspace/theme-settings";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import AiInput from "@/features/assistant/components/ai-input";
import { TaskCreateDialog } from "@/features/scheduling/components/TaskCreateDialog";
import TaskEditDialog from "@/features/scheduling/components/TaskEditDialog";
import TaskList from "@/features/scheduling/components/TaskList";
import type { TaskResponse, TaskConstraintsUpdateResponse } from "@/features/scheduling/types";
import WeeklyAgenda from "@/features/scheduling/components/WeeklyAgenda";

export default function WorkspaceHome() {
  const [latestTask, setLatestTask] = useState<TaskResponse | null>(null);

  const [editingTaskId, setEditingTaskId] = useState<string | null>(null);

  function handleTaskSaved(task: TaskResponse, result?: TaskConstraintsUpdateResponse) {
    setLatestTask(task);
    setEditingTaskId(null);
    if (result?.schedule_invalidated) {
      toast.success("修改已保存，请重新安排任务", { description: result.cancelled_block_ids.length ? `原有的 ${result.cancelled_block_ids.length} 个时间块已取消。` : "当前任务需要重新安排时间。", duration: 6000 });
    } else {
      toast.success("修改已保存", { description: task.title });
    }
  }

  function handleTaskCreated(task: TaskResponse) {
    setLatestTask(task);
    toast.success("任务创建成功", { description: task.title });
  }

  return (
    <article className="flex min-h-full w-full flex-col gap-6">
      {/* 顶部标题栏 */}
      <header className="flex flex-wrap items-start justify-between gap-5 pt-1">
        <div className="space-y-2">
          <p className="text-xs font-medium tracking-wide text-zinc-500">
            有谱 / 我的一天
          </p>
          <h1 className="text-2xl font-semibold tracking-tight text-zinc-900 sm:text-[1.625rem]">
            早上好，今天也要有谱！
          </h1>
          <p className="text-sm leading-6 text-zinc-500">
            告诉小谱，今天想要干什么？
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <TaskCreateDialog onCreated={handleTaskCreated} />
          <ThemeSettings />
          <Button variant="ghost" className="dw-glass-quiet h-11 rounded-full sm:h-10 px-3 text-zinc-600">
            个人
          </Button>
        </div>
      </header>

      {/* 主体内容 */}
      <div className="grid min-h-0 flex-1 grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1fr)_19rem]">
        <div className="flex min-w-0 flex-col gap-5">
          {/* 今日概览 */}
          <section className="grid gap-4 sm:grid-cols-2" aria-label="今日概览">
            <Card className="dw-glass-panel gap-3 rounded-[28px] py-4">
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-sm dw-text-accent">
                  <Leaf className="size-4" />
                  今日任务
                </CardTitle>
              </CardHeader>
              <CardContent>
                <p className="text-lg font-medium tracking-tight text-zinc-900">
                  从一件小事开始
                </p>
                <p className="mt-2 text-sm leading-5 text-zinc-500">
                  把待办记下来，让今天多一点从容。
                </p>
              </CardContent>
            </Card>

            <Card className="dw-glass-panel gap-3 rounded-[28px] py-4">
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-sm text-zinc-500">
                  <CloudSun className="size-4" />
                  今日天气
                </CardTitle>
              </CardHeader>
              <CardContent>
                <p className="text-lg font-medium tracking-tight text-zinc-900">
                  抬头看看，也很好
                </p>
                <p className="mt-2 text-sm leading-5 text-zinc-500">
                  天气服务尚未连接，记得留意出门的天气。
                </p>
              </CardContent>
            </Card>
          </section>

          {/* 今天的安排 */}
          <WeeklyAgenda taskRevision={latestTask} onEdit={setEditingTaskId} onTaskChanged={setLatestTask} />

          <AiInput />
        </div>

        {/* 最近创建 */}
        <aside className="min-h-0 min-w-0 xl:[contain:size]">
          <TaskList latestTask={latestTask} onEdit={setEditingTaskId} />
        </aside>
      </div>
      {editingTaskId && <TaskEditDialog key={editingTaskId} taskId={editingTaskId} onClose={() => setEditingTaskId(null)} onSaved={handleTaskSaved} />}
    </article>
  );
}
