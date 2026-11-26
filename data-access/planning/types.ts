export type TaskStatus = "pending" | "in_progress" | "completed" | "cancelled";

/** FastAPI 返回的原始结构 */
export interface AgendaItemDTO {
  id: string;
  type: "task_block" | "calendar_event";
  title: string;
  start_time: string;
  end_time: string;
  task_id: string | null;
  task_status: TaskStatus | null;
}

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

export interface TaskTimeBlockResponse {
  id: string;
  task_id: string;
  start_at: string;
  end_at: string;
  status: string;
}
