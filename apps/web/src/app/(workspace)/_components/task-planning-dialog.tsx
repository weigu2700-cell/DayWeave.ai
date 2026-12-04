"use client";

import { toast } from "sonner";
import AgendaItemDialog from "@/features/calendar/components/agenda-item-dialog";
import ScheduleDialog from "@/features/calendar/components/schedule-dialog";
import type { TaskTimeBlockResponse } from "@/features/calendar/types";
import type { TaskListItem } from "@/features/tasks/types";
import { notifyBusinessChanged } from "@/hooks/planning-refresh";
import { toDateKey } from "@/lib/datetime";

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
