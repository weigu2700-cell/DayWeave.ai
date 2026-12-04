/**
 * 前后端契约映射层。
 *
 * 所有后端 DTO 类型来自由 FastAPI OpenAPI 生成的 `generated.ts`。
 * 本文件提供稳定的业务命名；后端 schema 改名时只需调整这里的别名。
 * 前端有意收窄/放宽的字段在此集中 override，并用编译期护栏校验方向：
 * - Narrow: 我们的类型必须仍是生成契约的子类型。
 * - Widen: 生成契约必须仍可赋值给我们的类型（用于补回前端可选字段）。
 */

import type { components } from "@dayweave/api-client/schema";

import type { TaskStatus } from "@/types/task-status";

type Schemas = components["schemas"];

type Override<T, R> = Omit<T, keyof R> & R;

type Assert<T extends true> = T;

type Extends<A, B> = A extends B ? true : false;

/* ---------- 直接别名：生成物即契约 ---------- */

export type AgentRunRequest = Schemas["AgentRunRequest"];

export type AgentRunResponse = Schemas["AgentRunResponse"];

export type TaskCreateAndScheduleResponse = Schemas["CreateTaskAndScheduleResponse"];

export type TaskConstraintsUpdateRequest = Schemas["TaskConstraintsUpdateRequest"];

export type TaskTimeBlockResponse = Schemas["TaskTimeBlockResponse"];

export type CalendarEventInput = Schemas["CalendarEventCreate"];

export type CalendarEventResponse = Schemas["CalendarEventResponse"];

export type PublicUser = Schemas["UserResponse"];

/* ---------- 调整过的别名 ---------- */

/** 生成器把带 default 的字段视为必填；前端调用时可不传。 */
export type TaskCreateInput = Override<
  Schemas["TaskCreate"],
  {
    priority?: number;
    allow_split?: boolean;
  }
>;

export type TaskResponse = Override<
  Schemas["TaskResponse"],
  {
    status: TaskStatus;
    priority: 1 | 2 | 3;
  }
>;

export type TaskUpdateRequest = Override<
  Schemas["TaskUpdateRequest"],
  {
    title?: string;
    priority?: 1 | 2 | 3;
  }
>;

export type TaskConstraintsUpdateResponse = Override<
  Schemas["TaskConstraintsUpdateResponse"],
  {
    task: TaskResponse;
  }
>;

export type TaskListItem = Override<
  Schemas["TaskListItem"],
  {
    status: TaskStatus;
    priority: 1 | 2 | 3;
  }
>;

export type AgendaItemDTO = Override<
  Schemas["AgendaItemResponse"],
  {
    task_id: string | null;
    task_status: TaskStatus | null;
  }
>;

/* ---------- 编译期护栏 ---------- */

export type GuardTaskCreateInput = Assert<Extends<Schemas["TaskCreate"], TaskCreateInput>>;

export type GuardTaskResponse = Assert<Extends<TaskResponse, Schemas["TaskResponse"]>>;

export type GuardTaskUpdate = Assert<Extends<TaskUpdateRequest, Schemas["TaskUpdateRequest"]>>;

export type GuardConstraintsResponse = Assert<
  Extends<TaskConstraintsUpdateResponse, Schemas["TaskConstraintsUpdateResponse"]>
>;

export type GuardTaskListItem = Assert<Extends<TaskListItem, Schemas["TaskListItem"]>>;

export type GuardAgendaItem = Assert<Extends<AgendaItemDTO, Schemas["AgendaItemResponse"]>>;
