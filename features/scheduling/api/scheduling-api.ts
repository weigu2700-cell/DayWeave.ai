import type {
  TaskUpdateRequest,
  TaskEditRequest,
  TaskConstraintsUpdateRequest,
  TaskConstraintsUpdateResponse,
  TaskCreateInput,
  TaskResponse,
  ScheduleTaskInput,
  TaskTimeBlockResponse, TaskStatusUpdate,
} from "../types";

import {postJSON, getJSON, patchJSON} from "../../api/request"


export async function createTask(input: TaskCreateInput): Promise<TaskResponse> {
  return await postJSON<TaskResponse>("/api/tasks", input);
}

export async function scheduleTask(
  taskId: string,
  input: ScheduleTaskInput,
): Promise<TaskTimeBlockResponse> {
  return await postJSON<TaskTimeBlockResponse>(
    `/api/tasks/${encodeURIComponent(taskId)}/schedule`,
    input,
  );
}

export async function getListTasks(): Promise<TaskResponse[]> {
  return await getJSON<TaskResponse[]>("/api/tasks");
}


export async function patchTaskStatus(taskId: string, status: TaskStatusUpdate):Promise<TaskResponse> {
  return await patchJSON<TaskResponse>(`/api/tasks/${encodeURIComponent(taskId)}/status`, {status})
}
export function getTask(taskId: string): Promise<TaskResponse> {
  return getJSON<TaskResponse>(`/api/tasks/${encodeURIComponent(taskId)}`);
}

export function updateTask(
  taskId: string,
  data: TaskUpdateRequest,
): Promise<TaskResponse> {
  return patchJSON<TaskResponse>(`/api/tasks/${encodeURIComponent(taskId)}`, data);
}

export function updateTaskConstraints(
  taskId: string,
  data: TaskConstraintsUpdateRequest,
): Promise<TaskConstraintsUpdateResponse> {
  return patchJSON<TaskConstraintsUpdateResponse>(
    `/api/tasks/${encodeURIComponent(taskId)}/constraints`,
    data,
  );
}

export function editTask(taskId: string, data: TaskEditRequest): Promise<TaskConstraintsUpdateResponse> {
  return patchJSON<TaskConstraintsUpdateResponse>(`/api/tasks/${encodeURIComponent(taskId)}/edit`, data);
}
