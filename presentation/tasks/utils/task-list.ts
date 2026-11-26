import type { TaskListItem, TaskResponse } from "@/data-access/tasks/types";

export function isActiveTask(task: TaskResponse) {
  return task.status === "pending" || task.status === "in_progress";
}

export function isUnscheduledTask(task: TaskListItem) {
  return isActiveTask(task) && !task.scheduled_block_id;
}

export function taskDeadline(task: TaskResponse) {
  return task.deadline_at ? Date.parse(task.deadline_at) : Infinity;
}
