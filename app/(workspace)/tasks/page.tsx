"use client";

import { toast } from "sonner";
import { notifyBusinessChanged } from "@/features/agenda/utils/business-events";
import { TaskCreateDialog } from "@/features/scheduling/components/TaskCreateDialog";
import TaskWorkspace from "@/features/scheduling/components/TaskWorkspace";

export default function TasksPage() {
  return (
    <section className="dw-page">
      <header className="dw-page-header">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">任务管理</h1>
          <p className="mt-2 text-sm text-zinc-600">管理任务、状态和排程。</p>
        </div>
        <TaskCreateDialog
          onCreated={(task) => {
            notifyBusinessChanged();
            toast.success("任务已创建", { description: task.title });
          }}
        />
      </header>
      <TaskWorkspace />
    </section>
  );
}
