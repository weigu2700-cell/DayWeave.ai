import { toLocalDateTime } from "@/lib/datetime";
import type { TaskCreateAndScheduleResponse, TaskEditRequest, TaskListItem, TaskResponse } from "./types";

export interface TaskFormValues {
  title: string;
  description: string;
  estimated_minutes: number;
  priority: 1 | 2 | 3;
  earliest_start_at: string;
  preferred_end_at: string;
  deadline_at: string;
  allow_split: boolean;
}

export function taskFormValues(task?: TaskResponse): TaskFormValues {
  return {
    title: task?.title ?? "",
    description: task?.description ?? "",
    estimated_minutes: task?.estimated_minutes ?? 60,
    priority: (task?.priority ?? 2) as 1 | 2 | 3,
    earliest_start_at: optionalLocalDateTime(task?.earliest_start_at ?? null),
    preferred_end_at: optionalLocalDateTime(task?.preferred_end_at ?? null),
    deadline_at: optionalLocalDateTime(task?.deadline_at ?? null),
    allow_split: task?.allow_split ?? false,
  };
}

export function taskFormPayload(values: TaskFormValues): TaskEditRequest {
  return {
    ...values,
    title: values.title.trim(),
    description: values.description || null,
    earliest_start_at: values.earliest_start_at ? new Date(values.earliest_start_at).toISOString() : null,
    preferred_end_at: values.preferred_end_at ? new Date(values.preferred_end_at).toISOString() : null,
    deadline_at: values.deadline_at ? new Date(values.deadline_at).toISOString() : null,
  };
}

export function taskFormChanges(initial: TaskFormValues, current: TaskFormValues): TaskEditRequest {
  const changes: Record<string, unknown> = {};
  const payload = taskFormPayload(current);
  for (const key of Object.keys(initial) as (keyof TaskFormValues)[]) {
    const before = key === "title" ? initial[key].trim() : initial[key];
    const after = key === "title" ? current[key].trim() : current[key];
    // Compare displayed dates first so untouched seconds and offsets aren't overwritten.
    if (before !== after) changes[key] = payload[key];
  }
  return changes as TaskEditRequest;
}

export function isActiveTask(task: TaskResponse) {
  return task.status === "pending" || task.status === "in_progress";
}

export function isUnscheduledTask(task: TaskListItem) {
  return isActiveTask(task) && !task.scheduled_block_id;
}

export function taskDeadline(task: TaskResponse) {
  return task.deadline_at ? Date.parse(task.deadline_at) : Infinity;
}

export function schedulingMessage(scheduling: TaskCreateAndScheduleResponse["scheduling"]): string {
  switch (scheduling.state) {
    case "not_attempted":
      return scheduling.reason === "no_planning_window" ? "尚未提供可用时段，可手动安排。" : "尚未尝试自动排程。";
    case "failed":
      return "自动排程失败，可检查任务和日历后手动安排。";
    case "unknown":
      return "暂时无法确认排程结果，请先核对日历。";
    case "succeeded":
      if (scheduling.coverage === "needs_confirmation") return "已有安排的执行结果待确认，请先核对日历。";
      if (scheduling.unallocated_minutes === 0) return "任务已安排。";
      if (scheduling.unallocated_minutes !== null) {
        return scheduling.allocated_minutes
          ? `已安排 ${scheduling.allocated_minutes} 分钟，剩余 ${scheduling.unallocated_minutes} 分钟。`
          : `未找到合适的时段，剩余 ${scheduling.unallocated_minutes} 分钟。`;
      }
      return "排程已处理，请核对日历。";
  }
}

function optionalLocalDateTime(value: string | null): string {
  return value ? toLocalDateTime(value) : "";
}
