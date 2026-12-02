import type { TaskStatus } from "@/types/task-status";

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

export interface TaskCreateAndScheduleResponse {
  task_id: string;
  scheduling: {
    state: "succeeded" | "not_attempted" | "failed" | "unknown";
    reason: string | null;
    coverage: string | null;
    allocated_minutes: number | null;
    unallocated_minutes: number | null;
    block_ids: string[];
  };
}

export interface TaskResponse {
  id: string;
  user_id: string;
  title: string;
  description: string | null;
  estimated_minutes: number;
  priority: number;
  allow_split: boolean;
  status: TaskStatus;
  earliest_start_at: string | null;
  preferred_end_at: string | null;
  deadline_at: string | null;
  created_at: string;
  updated_at: string;
}

export type TaskStatusUpdate = Exclude<TaskStatus, "pending">;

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

