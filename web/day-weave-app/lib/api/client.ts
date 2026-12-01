import { ApiError } from "./errors";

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

async function requestJSON<TResponse>(
  path: string,
  method: "GET" | "POST" | "PATCH" | "DELETE",
  body?: unknown,
  signal?: AbortSignal,
): Promise<TResponse> {
  const response = await fetch(path, {
    method,
    headers: method === "DELETE" ? undefined : { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });

  return readJSON<TResponse>(response);
}

export function postJSON<TResponse>(path: string, body?: unknown, signal?: AbortSignal): Promise<TResponse> {
  return requestJSON<TResponse>(path, "POST", body, signal);
}

export function getJSON<TResponse>(path: string): Promise<TResponse> {
  return requestJSON<TResponse>(path, "GET");
}

export function patchJSON<TResponse>(path: string, body: unknown): Promise<TResponse> {
  return requestJSON<TResponse>(path, "PATCH", body);
}

export function deleteJSON(path: string): Promise<unknown> {
  return requestJSON(path, "DELETE");
}
