/**
 * 编译期契约断言：证明 OpenAPI schema → generated.ts → 业务别名 → 窄类型 链路成立。
 * 由 tsc 校验，无需测试框架。
 */

import type { components, paths } from "@dayweave/api-client/schema";

import type { AgentRunRequest, AgentRunResponse, TaskResponse } from "./index";

import type { TaskStatus } from "@/types/task-status";

type Assert<T extends true> = T;

type Extends<A, B> = A extends B ? true : false;

type Has<K extends PropertyKey, O> = K extends keyof O ? true : false;

type Schemas = components["schemas"];

export type SchemasPresent = Assert<Has<"AgentRunRequest", Schemas>>;

export type AgentPathPresent = Assert<Has<"/api/v1/agent/run", paths>>;

export type AgentRequestFaithful = Assert<Extends<AgentRunRequest, Schemas["AgentRunRequest"]>>;

export type AgentResponseFaithful = Assert<Extends<AgentRunResponse, Schemas["AgentRunResponse"]>>;

export type StatusNarrowed = Assert<Extends<TaskResponse["status"], TaskStatus>>;

export type PriorityNarrowed = Assert<Extends<TaskResponse["priority"], 1 | 2 | 3>>;
