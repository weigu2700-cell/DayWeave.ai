import type { TaskStatus } from "@/types/task-status";

export type { AgendaItemDTO, CalendarEventInput, CalendarEventResponse, TaskTimeBlockResponse } from "@/types/api";

/** 前端使用的结构 */
export interface AgendaItem {
  id: string;
  type: "task_block" | "calendar_event";
  title: string;
  startAt: string;
  endAt: string;
  taskId: string | null;
  taskStatus: TaskStatus | null;
}

export interface ScheduleTaskInput {
  window_start: string;
  window_end: string;
}
