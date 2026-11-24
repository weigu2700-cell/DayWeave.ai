"use client";

import { useState } from "react";
import { Plus } from "lucide-react";
import { useWorkspaceTheme } from "@/components/workspace/workspace-theme";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";

import TaskCreateForm from "@/features/scheduling/components/TaskCreateForm";
import type { TaskResponse } from "@/features/scheduling/types";

interface TaskCreateDialogProps {
  onCreated?: (task: TaskResponse) => void;
}

export function TaskCreateDialog({ onCreated }: TaskCreateDialogProps) {
  const [open, setOpen] = useState(false);
  const { theme } = useWorkspaceTheme();

  function handleCreated(task: TaskResponse) {
    setOpen(false);
    onCreated?.(task);
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger
        render={
          <Button className="h-11 gap-2 rounded-full px-4 text-white sm:h-10" />
        }
      >
        <Plus className="size-4" />
        添加任务
      </DialogTrigger>

      <DialogContent data-theme={theme} className="dw-glass-dialog flex max-h-[calc(100dvh-2rem)] w-[calc(100vw-2rem)] max-w-3xl flex-col gap-0 overflow-hidden sm:max-w-3xl rounded-[32px] p-0">
        <DialogHeader className="dw-glass-dialog-header dw-glass-divider shrink-0 space-y-1 border-b px-5 py-4 pr-12 text-left sm:px-7">
          <DialogTitle className="text-xl font-semibold tracking-tight text-zinc-900">
            创建新任务
          </DialogTitle>
          <DialogDescription className="text-sm leading-6 text-zinc-500">
            记录你的待办事项，设置时间约束，让每件事都有安排。
          </DialogDescription>
        </DialogHeader>

        <TaskCreateForm
          onSuccess={handleCreated}
          onCancel={() => setOpen(false)}
        />
      </DialogContent>
    </Dialog>
  );
}
