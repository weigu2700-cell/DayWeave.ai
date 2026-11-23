import type {
  TaskCreateInput,
  TaskResponse,
  ScheduleTaskInput,
  TaskTimeBlockResponse,
} from "../types";

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly detail: unknown,
  ) {
    super(`API request failed: ${status}`);
    this.name = "ApiError";
  }
}

async function readJSON<TResponse>(response: Response): Promise<TResponse> {
  const text = await response.text();

  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }

  if (!response.ok) {
    const detail =
      typeof data === "object" && data !== null && "detail" in data
        ? data.detail
        : (data ?? (response.statusText || `HTTP ${response.status}`));

    throw new ApiError(response.status, detail);
  }

  return data as TResponse;
}

async function postJSON<TResponse>(
  path: string,
  body: unknown,
): Promise<TResponse> {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  return readJSON<TResponse>(response);
}

async function getJSON<TResponse>(path: string): Promise<TResponse> {
  const response = await fetch(path, {
    method: "GET",
    headers: { "Content-Type": "application/json" },
  });

  return readJSON<TResponse>(response);
}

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
