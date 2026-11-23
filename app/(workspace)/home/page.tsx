"use client";

import { useState } from "react";
import { CalendarDays, CloudSun, Leaf } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import ThemeSettings from "@/components/workspace/theme-settings";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import AiInput from "@/features/assistant/components/ai-input";
import { TaskCreateDialog } from "@/features/scheduling/components/TaskCreateDialog";
import TaskList from "@/features/scheduling/components/TaskList";
import type { TaskResponse } from "@/features/scheduling/types";

export default function WorkspaceHome() {
  const [latestTask, setLatestTask] = useState<TaskResponse | null>(null);

  function handleTaskCreated(task: TaskResponse) {
    setLatestTask(task);
    toast.success("任务创建成功", { description: task.title });
  }

  return (
    <article className="mx-auto flex min-h-full w-full max-w-7xl flex-col gap-6 xl:h-full xl:min-h-0">
      {/* 顶部标题栏 */}
      <header className="flex flex-wrap items-start justify-between gap-5 pt-1">
        <div className="space-y-2">
          <p className="text-xs font-medium tracking-wide text-zinc-500">
            有谱 / 我的一天
          </p>
          <h1 className="text-2xl font-semibold tracking-tight text-zinc-900 sm:text-3xl">
            早上好，今天也要有谱！
          </h1>
          <p className="text-sm leading-6 text-zinc-500">
            告诉小谱，今天想要干什么？
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <TaskCreateDialog onCreated={handleTaskCreated} />
          <ThemeSettings />
          <Button variant="ghost" className="dw-glass-quiet h-11 rounded-full px-3 text-zinc-600">
            个人
          </Button>
        </div>
      </header>

      {/* 主体内容 */}
      <div className="grid min-h-0 flex-1 grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1fr)_320px]">
        <div className="flex min-w-0 flex-col gap-5">
          {/* 今日概览 */}
          <section className="grid gap-4 sm:grid-cols-2" aria-label="今日概览">
            <Card className="dw-glass-panel gap-3 rounded-[28px] py-5">
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-sm dw-text-accent">
                  <Leaf className="size-4" />
                  今日任务
                </CardTitle>
              </CardHeader>
              <CardContent>
                <p className="text-xl font-medium tracking-tight text-zinc-900">
                  从一件小事开始
                </p>
                <p className="mt-2 text-sm leading-6 text-zinc-500">
                  把待办记下来，让今天多一点从容。
                </p>
              </CardContent>
            </Card>

            <Card className="dw-glass-panel gap-3 rounded-[28px] py-5">
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-sm text-zinc-500">
                  <CloudSun className="size-4" />
                  今日天气
                </CardTitle>
              </CardHeader>
              <CardContent>
                <p className="text-xl font-medium tracking-tight text-zinc-900">
                  抬头看看，也很好
                </p>
                <p className="mt-2 text-sm leading-6 text-zinc-500">
                  天气服务尚未连接，记得留意出门的天气。
                </p>
              </CardContent>
            </Card>
          </section>

          {/* 今天的安排 */}
          <Card className="dw-glass-panel min-h-64 flex-1 rounded-[28px]">
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <CalendarDays className="size-4 dw-text-secondary" />
                今天的安排
              </CardTitle>
            </CardHeader>
            <CardContent className="flex flex-1 flex-col items-center justify-center gap-4 py-12 text-center">
              <span className="dw-glass-icon grid size-14 place-items-center rounded-full">
                <CalendarDays
                  className="size-6 dw-text-secondary"
                  strokeWidth={1.5}
                />
              </span>
              <div>
                <p className="text-base font-medium text-zinc-700">
                  给今天留一点空白
                </p>
                <p className="mt-2 max-w-xs text-sm leading-7 text-zinc-500">
                  日程视图还在准备中。你可以先添加任务，
                  <br className="hidden sm:block" />
                  在右侧查看最近创建的事项。
                </p>
              </div>
            </CardContent>
          </Card>

          <AiInput />
        </div>

        {/* 最近创建 */}
        <aside className="min-h-0 min-w-0 xl:overflow-hidden">
          <TaskList latestTask={latestTask} />
        </aside>
      </div>
    </article>
  );
}
