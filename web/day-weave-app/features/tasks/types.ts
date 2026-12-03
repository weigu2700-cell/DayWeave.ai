import type { TaskConstraintsUpdateRequest, TaskUpdateRequest } from "@/types/api";
import type { TaskStatus } from "@/types/task-status";

export type {
  TaskCreateInput,
  TaskCreateAndScheduleResponse,
  TaskResponse,
  TaskUpdateRequest,
  TaskConstraintsUpdateRequest,
  TaskConstraintsUpdateResponse,
  TaskListItem,
} from "@/types/api";

export type TaskStatusUpdate = Exclude<TaskStatus, "pending">;

export type TaskEditRequest = TaskUpdateRequest & TaskConstraintsUpdateRequest;
