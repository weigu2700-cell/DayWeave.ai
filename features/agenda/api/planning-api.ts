import { ApiError, getJSON, patchJSON, postJSON, readJSON } from "../../api/request";
import type { TaskTimeBlockResponse } from "../../scheduling/types";

export interface CalendarEventInput {
  title: string;
  description?: string | null;
  start_at: string;
  end_at: string;
}
export interface CalendarEventResponse extends CalendarEventInput {
  id: string;
  user_id: string;
}
export const getEvent = (id: string) =>
  getJSON<CalendarEventResponse>(`/api/calendar-events/${encodeURIComponent(id)}`);
export const createEvent = (data: CalendarEventInput) => postJSON<CalendarEventResponse>("/api/calendar-events", data);
export const updateEvent = (id: string, data: Partial<CalendarEventInput>) =>
  patchJSON<CalendarEventResponse>(`/api/calendar-events/${encodeURIComponent(id)}`, data);
export const getBlock = (id: string) => getJSON<TaskTimeBlockResponse>(`/api/task-blocks/${encodeURIComponent(id)}`);
export const moveBlock = (id: string, data: { start_at: string; end_at: string }) =>
  patchJSON<TaskTimeBlockResponse>(`/api/task-blocks/${encodeURIComponent(id)}`, data);

export async function deletePlanningItem(kind: "calendar-events" | "task-blocks", id: string) {
  const response = await fetch(`/api/${kind}/${encodeURIComponent(id)}`, { method: "DELETE" });
  return readJSON<unknown>(response);
}

export function planningError(error: unknown): string {
  if (error instanceof ApiError) {
    if (typeof error.detail === "string") return error.detail;
    if (error.status === 422) return "时间或字段格式不正确，请检查输入。";
    if (error.status === 404) return "数据已不存在，请关闭并刷新页面。";
    return `操作失败（HTTP ${error.status}），请重试。`;
  }
  return "网络异常，无法确认是否保存。请刷新核对后再试。";
}

export function toLocalDateTime(value: string | Date): string {
  const date = new Date(value);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}
