"use client";

import { useState } from "react";
import { Plus } from "lucide-react";
import { toast } from "sonner";
import { notifyBusinessChanged } from "@/presentation/hooks/planning-refresh";
import { useWorkspaceTheme } from "@/presentation/workspace/workspace-theme";
import { Button } from "@/presentation/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/presentation/components/ui/dialog";

import TaskForm from "./task-form";
import type { TaskResponse } from "@/data-access/tasks/types";

export function TaskCreateDialog() {
  const [open, setOpen] = useState(false);
  const { theme } = useWorkspaceTheme();

  function handleCreated(task: TaskResponse) {
    setOpen(false);
    notifyBusinessChanged();
    toast.success("任务已创建", { description: task.title });
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={<Button className="dw-touch h-11 gap-2 rounded-full px-4 text-white sm:h-10" />}>
        <Plus className="size-4" />
        添加任务
      </DialogTrigger>

      <DialogContent
        data-theme={theme}
        className="dw-glass-dialog dw-desktop-modal flex max-h-[calc(100dvh-2rem)] w-[calc(100vw-2rem)] max-w-3xl flex-col gap-0 overflow-hidden sm:max-w-3xl rounded-[32px] p-0"
      >
        <DialogHeader className="dw-glass-dialog-header dw-glass-divider shrink-0 space-y-1 border-b px-5 py-4 pr-12 text-left sm:px-7">
          <DialogTitle className="text-xl font-semibold tracking-tight text-zinc-900">创建新任务</DialogTitle>
          <DialogDescription className="text-sm leading-6 text-zinc-500">
            记录你的待办事项，设置时间约束，让每件事都有安排。
          </DialogDescription>
        </DialogHeader>

        <TaskForm onSuccess={handleCreated} onCancel={() => setOpen(false)} />
      </DialogContent>
    </Dialog>
  );
}
