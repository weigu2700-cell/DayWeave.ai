"use client";

import { useRef, useState } from "react";
import { Plus } from "lucide-react";
import { toast } from "sonner";
import { notifyBusinessChanged } from "@/hooks/planning-refresh";
import { useWorkspaceTheme } from "@/providers/workspace-theme";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";

import { TaskForm } from "./task-form";
import type { TaskCreateInput } from "@/features/tasks/types";
import { useTaskCreation } from "../hooks/use-task-creation";
import { schedulingMessage } from "../utils";

export function TaskCreateDialog() {
  const [open, setOpen] = useState(false);
  const saving = useRef(false);
  const createTask = useTaskCreation();
  const { theme } = useWorkspaceTheme();

  async function handleCreate(input: TaskCreateInput) {
    const { scheduling } = await createTask(input);
    setOpen(false);
    notifyBusinessChanged();
    toast.success("任务已创建", { description: schedulingMessage(scheduling) });
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(nextOpen) => {
        if (nextOpen || !saving.current) setOpen(nextOpen);
      }}
    >
      <DialogTrigger render={<Button className="dw-touch h-11 gap-2 rounded-full px-4 text-primary-foreground sm:h-10" />}>
        <Plus className="size-4" />
        添加任务
      </DialogTrigger>

      <DialogContent
        data-theme={theme}
        className="dw-glass-dialog dw-desktop-modal flex max-h-[calc(100dvh-2rem)] w-[calc(100vw-2rem)] max-w-3xl flex-col gap-0 overflow-hidden sm:max-w-3xl rounded-[32px] p-0"
      >
        <DialogHeader className="dw-glass-dialog-header dw-glass-divider shrink-0 space-y-1 border-b px-5 py-4 pr-12 text-left sm:px-7">
          <DialogTitle className="text-xl font-semibold tracking-tight text-foreground">创建新任务</DialogTitle>
          <DialogDescription className="text-sm leading-6 text-muted-foreground">
            记录你的待办事项，设置时间约束，让每件事都有安排。
          </DialogDescription>
        </DialogHeader>

        <TaskForm
          onCreate={handleCreate}
          onCancel={() => setOpen(false)}
          onSavingChange={(value) => {
            saving.current = value;
          }}
        />
      </DialogContent>
    </Dialog>
  );
}
