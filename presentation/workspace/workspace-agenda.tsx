"use client";

import { useState } from "react";
import { toast } from "sonner";
import WeeklyAgenda from "@/presentation/planning/weekly-agenda";
import { patchTaskStatus } from "@/data-access/tasks/tasks-api";
import TaskEditDialog from "@/presentation/tasks/task-edit-dialog";
import { notifyBusinessChanged } from "@/presentation/hooks/planning-refresh";
import { requestErrorMessage } from "@/presentation/shared/request-error-message";

interface Props {
  initialDate?: string;
  full?: boolean;
  onDateChange?: (day: string) => void;
}

export default function WorkspaceAgenda(props: Props) {
  const [editing, setEditing] = useState<string | null>(null);
  const [pending, setPending] = useState<Set<string>>(new Set());

  async function complete(id: string) {
    if (pending.has(id)) return;
    setPending((ids) => new Set(ids).add(id));
    try {
      await patchTaskStatus(id, "completed");
      toast.success("任务已完成");
      notifyBusinessChanged();
    } catch (err) {
      toast.error(requestErrorMessage(err));
    } finally {
      setPending((ids) => new Set([...ids].filter((value) => value !== id)));
    }
  }

  return (
    <>
      <WeeklyAgenda {...props} pendingTaskIds={pending} onCompleteTask={complete} onEditTask={setEditing} />
      {editing && <TaskEditDialog key={editing} taskId={editing} onClose={() => setEditing(null)} />}
    </>
  );
}
