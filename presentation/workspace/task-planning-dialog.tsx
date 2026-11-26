"use client";

import { toast } from "sonner";
import AgendaItemDialog from "@/presentation/planning/agenda-item-dialog";
import ScheduleDialog from "@/presentation/planning/schedule-dialog";
import type { TaskTimeBlockResponse } from "@/data-access/planning/types";
import type { TaskListItem } from "@/data-access/tasks/types";
import { notifyBusinessChanged } from "@/presentation/hooks/planning-refresh";
import { toDateKey } from "@/presentation/shared/date";

export type TaskPlanningSelection =
  { kind: "new"; task: TaskListItem } | { kind: "existing"; id: string; title: string };

interface Props {
  selection: TaskPlanningSelection;
  initialDate?: string;
  onClose: () => void;
  onScheduled?: (block: TaskTimeBlockResponse) => void;
}

export default function TaskPlanningDialog({ selection, initialDate, onClose, onScheduled }: Props) {
  if (selection.kind === "existing") {
    return <AgendaItemDialog kind="task-blocks" id={selection.id} title={selection.title} onClose={onClose} />;
  }

  return (
    <ScheduleDialog
      task={selection.task}
      initialDate={initialDate}
      onClose={onClose}
      onScheduled={(block) => {
        onClose();
        onScheduled?.(block);
        notifyBusinessChanged();
        const start = new Date(block.start_at);
        toast.success("任务已安排", {
          description: `${toDateKey(start)} ${start.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" })}`,
        });
      }}
    />
  );
}
