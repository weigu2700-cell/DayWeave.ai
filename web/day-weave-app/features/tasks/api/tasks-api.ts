import type {
  TaskUpdateRequest,
  TaskEditRequest,
  TaskConstraintsUpdateRequest,
  TaskConstraintsUpdateResponse,
  TaskCreateInput,
  TaskCreateAndScheduleResponse,
  TaskResponse,
  TaskListItem,
  TaskStatusUpdate,
} from "../types";

import { postJSON, getJSON, patchJSON } from "@/lib/api/client";

export async function createTask(input: TaskCreateInput): Promise<TaskResponse> {
  return await postJSON<TaskResponse>("/api/tasks", input);
}

export function createTaskAndSchedule(input: TaskCreateInput, key: string): Promise<TaskCreateAndScheduleResponse> {
  return postJSON<TaskCreateAndScheduleResponse>(
    "/api/tasks/create-and-schedule",
    { task: input },
    undefined,
    { "Idempotency-Key": key },
  );
}

export async function getListTasks(): Promise<TaskListItem[]> {
  return await getJSON<TaskListItem[]>("/api/tasks");
}

export async function patchTaskStatus(taskId: string, status: TaskStatusUpdate): Promise<TaskResponse> {
  return await patchJSON<TaskResponse>(`/api/tasks/${encodeURIComponent(taskId)}/status`, { status });
}

export function getTask(taskId: string): Promise<TaskResponse> {
  return getJSON<TaskResponse>(`/api/tasks/${encodeURIComponent(taskId)}`);
}

export function updateTask(taskId: string, data: TaskUpdateRequest): Promise<TaskResponse> {
  return patchJSON<TaskResponse>(`/api/tasks/${encodeURIComponent(taskId)}`, data);
}

export function updateTaskConstraints(
  taskId: string,
  data: TaskConstraintsUpdateRequest,
): Promise<TaskConstraintsUpdateResponse> {
  return patchJSON<TaskConstraintsUpdateResponse>(`/api/tasks/${encodeURIComponent(taskId)}/constraints`, data);
}

export function editTask(taskId: string, data: TaskEditRequest): Promise<TaskConstraintsUpdateResponse> {
  return patchJSON<TaskConstraintsUpdateResponse>(`/api/tasks/${encodeURIComponent(taskId)}/edit`, data);
}
