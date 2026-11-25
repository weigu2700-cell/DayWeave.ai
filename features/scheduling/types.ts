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

export interface TaskCreateInput {
  title: string;
  description?: string | null;
  estimated_minutes: number;
  priority?: number;
  allow_split?: boolean;
  earliest_start_at?: string | null;
  preferred_end_at?: string | null;
  deadline_at?: string | null;
}

export interface TaskResponse {
  id: string;
  user_id: string;
  title: string;
  description: string | null;
  estimated_minutes: number;
  priority: number;
  allow_split: boolean;
  status: string;
  earliest_start_at: string | null;
  preferred_end_at: string | null;
  deadline_at: string | null;
  created_at: string;
  updated_at: string;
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

export type TaskStatusUpdate = "in_progress" | "completed" | "cancelled";

export interface TaskUpdateRequest {
  title?: string;
  description?: string | null;
  priority?: 1 | 2 | 3;
}

export interface TaskConstraintsUpdateRequest {
  estimated_minutes?: number;
  earliest_start_at?: string | null;
  preferred_end_at?: string | null;
  deadline_at?: string | null;
  allow_split?: boolean;
}

export interface TaskConstraintsUpdateResponse {
  task: TaskResponse;
  schedule_invalidated: boolean;
  cancelled_block_ids: string[];
}

export type TaskEditRequest = TaskUpdateRequest & TaskConstraintsUpdateRequest;

export interface TaskListItem extends TaskResponse {
  scheduled_block_id: string | null;
}
