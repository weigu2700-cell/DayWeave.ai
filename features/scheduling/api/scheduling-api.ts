import type {
  TaskCreateInput,
  TaskResponse,
  ScheduleTaskInput,
  TaskTimeBlockResponse,
} from "../types";

import {postJSON, getJSON} from "../../api/request"


export function createTask(input: TaskCreateInput): Promise<TaskResponse> {
  return postJSON<TaskResponse>("/api/tasks", input);
}

export function scheduleTask(
  taskId: string,
  input: ScheduleTaskInput,
): Promise<TaskTimeBlockResponse> {
  return postJSON<TaskTimeBlockResponse>(
    `/api/tasks/${encodeURIComponent(taskId)}/schedule`,
    input,
  );
}

export function getListTasks(): Promise<TaskResponse[]> {
  return getJSON<TaskResponse[]>("/api/tasks");
}
