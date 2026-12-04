import type { TaskListItem } from "@/features/tasks/types";
import { isActiveTask, taskDeadline } from "@/features/tasks/utils";

export function tasksDueByEndOfDay(tasks: TaskListItem[], now: number): TaskListItem[] {
  const end = new Date(now).setHours(24, 0, 0, 0);
  return tasks.filter((task) => isActiveTask(task) && task.deadline_at && taskDeadline(task) < end)
    .toSorted((a, b) => taskDeadline(a) - taskDeadline(b));
}
