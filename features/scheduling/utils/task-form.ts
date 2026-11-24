import type { TaskResponse, TaskEditRequest } from "../types";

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

function localDateTime(value: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export function taskFormValues(task?: TaskResponse): TaskFormValues {
  return {
    title: task?.title ?? "",
    description: task?.description ?? "",
    estimated_minutes: task?.estimated_minutes ?? 60,
    priority: (task?.priority ?? 2) as 1 | 2 | 3,
    earliest_start_at: localDateTime(task?.earliest_start_at ?? null),
    preferred_end_at: localDateTime(task?.preferred_end_at ?? null),
    deadline_at: localDateTime(task?.deadline_at ?? null),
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
