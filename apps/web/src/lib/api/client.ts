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
  additionalHeaders?: HeadersInit,
): Promise<TResponse> {
  const headers = new Headers(additionalHeaders);
  if (method !== "DELETE") headers.set("Content-Type", "application/json");
  const response = await fetch(path, {
    method,
    headers,
    body: JSON.stringify(body),
    signal,
  });

  return readJSON<TResponse>(response);
}

export function postJSON<TResponse>(
  path: string,
  body?: unknown,
  signal?: AbortSignal,
  headers?: HeadersInit,
): Promise<TResponse> {
  return requestJSON<TResponse>(path, "POST", body, signal, headers);
}

export function getJSON<TResponse>(path: string, signal?: AbortSignal): Promise<TResponse> {
  return requestJSON<TResponse>(path, "GET", undefined, signal);
}

export function patchJSON<TResponse>(path: string, body: unknown): Promise<TResponse> {
  return requestJSON<TResponse>(path, "PATCH", body);
}

export function deleteJSON(path: string): Promise<unknown> {
  return requestJSON(path, "DELETE");
}
