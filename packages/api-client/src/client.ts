import { ApiClientError } from "./errors";
import type { paths } from "./generated/schema";

/** 与运行环境无关的最小传输接口；由调用方提供 fetch 和认证。 */
export type FetchLike = (
  url: string,
  init: { method: string; headers: Record<string, string>; body?: string },
) => Promise<{ ok: boolean; status: number; statusText: string; text(): Promise<string> }>;

export interface ApiClientOptions {
  baseUrl: string;
  fetch: FetchLike;
  auth?: () => string | null | undefined | Promise<string | null | undefined>;
}

export interface ApiRequestOptions {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
  headers?: Record<string, string>;
  pathParams?: Record<string, string | number>;
  query?: Record<string, string | number | boolean | null | undefined>;
}

export function createApiClient(options: ApiClientOptions) {
  const baseUrl = options.baseUrl.replace(/\/+$/, "");
  return {
    async request<T>(path: keyof paths, request: ApiRequestOptions = {}): Promise<T> {
      const headers: Record<string, string> = { Accept: "application/json", ...request.headers };
      const token = await options.auth?.();
      if (token) headers.Authorization = `Bearer ${token}`;
      const init: Parameters<FetchLike>[1] = { method: request.method ?? "GET", headers };
      if (request.body !== undefined) {
        headers["Content-Type"] = "application/json";
        init.body = JSON.stringify(request.body);
      }
      const resolvedPath = path.replace(/\{([^}]+)\}/g, (_, key: string) => {
        const value = request.pathParams?.[key];
        if (value === undefined) throw new Error(`Missing path parameter: ${key}`);
        return encodeURIComponent(String(value));
      });
      const query = Object.entries(request.query ?? {})
        .filter(([, value]) => value !== null && value !== undefined)
        .map(([key, value]) => `${encodeURIComponent(key)}=${encodeURIComponent(String(value))}`)
        .join("&");
      const response = await options.fetch(`${baseUrl}${resolvedPath}${query ? `?${query}` : ""}`, init);
      const raw = await response.text();
      let data: unknown = null;
      if (raw) {
        try { data = JSON.parse(raw); } catch { data = raw; }
      }
      if (!response.ok) {
        const detail = typeof data === "object" && data !== null && "detail" in data
          ? data.detail : (data ?? (response.statusText || `HTTP ${response.status}`));
        throw new ApiClientError(response.status, detail);
      }
      return data as T;
    },
  };
}
