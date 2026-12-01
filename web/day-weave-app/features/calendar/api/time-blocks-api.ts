import { deleteJSON, getJSON, patchJSON, postJSON } from "@/lib/api/client";
import type { ScheduleTaskInput, TaskTimeBlockResponse } from "../types";

export async function scheduleTask(taskId: string, input: ScheduleTaskInput): Promise<TaskTimeBlockResponse> {
  return await postJSON<TaskTimeBlockResponse>(`/api/tasks/${encodeURIComponent(taskId)}/schedule`, input);
}

export const getBlock = (id: string) => getJSON<TaskTimeBlockResponse>(`/api/task-blocks/${encodeURIComponent(id)}`);

export const moveBlock = (id: string, data: { start_at: string; end_at: string }) =>
  patchJSON<TaskTimeBlockResponse>(`/api/task-blocks/${encodeURIComponent(id)}`, data);

export const cancelBlock = (id: string) => deleteJSON(`/api/task-blocks/${encodeURIComponent(id)}`);
