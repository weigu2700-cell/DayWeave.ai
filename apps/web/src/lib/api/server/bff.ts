import "server-only";

import { checkWriteOrigin } from "./origin";

import { backendFetch, BackendRequestError } from "@/lib/api/server/backend-fetch";

export function bffError(status: number, detail: string) {
  return Response.json({ detail }, { status, headers: { "Cache-Control": "no-store" } });
}

export function bffAccessError(request: Request) {
  // Preserve the existing production gate while authentication is being integrated.
  if (process.env.NODE_ENV !== "development") {
    return bffError(503, "Authentication is not configured");
  }

  if (["GET", "HEAD", "OPTIONS"].includes(request.method)) return null;

  const error = checkWriteOrigin(request.headers.get("origin"), process.env.APP_ORIGIN);
  if (error === 500) return bffError(500, "服务配置不完整");
  if (error === 403) return bffError(403, "非法请求来源");
  return null;
}

export function bffFailure(error: unknown, signal: AbortSignal) {
  if (signal.aborted) return bffError(499, "请求已取消");
  if (error instanceof BackendRequestError) return bffError(error.status, error.message);
  return bffError(500, "服务异常");
}

export async function proxyBackend(
  request: Request,
  path: string,
  { forwardBody = true, forwardIdempotencyKey = false, timeoutMs }: { forwardBody?: boolean; forwardIdempotencyKey?: boolean; timeoutMs?: number } = {},
) {
  const accessError = bffAccessError(request);
  if (accessError) return accessError;

  let body: string | undefined;
  const headers = new Headers({ Accept: "application/json" });
  if (forwardIdempotencyKey) {
    const key = request.headers.get("Idempotency-Key");
    if (key !== null) headers.set("Idempotency-Key", key);
  }

  if (forwardBody && ["POST", "PUT", "PATCH"].includes(request.method)) {
    try {
      body = await request.text();
    } catch {
      return request.signal.aborted ? bffError(499, "请求已取消") : bffError(400, "无法读取请求体");
    }

    headers.set("Content-Type", request.headers.get("content-type") ?? "application/json");
  }

  try {
    const upstream = await backendFetch(path, { method: request.method, headers, body, signal: request.signal, timeoutMs });

    const responseHeaders = new Headers({ "Cache-Control": "no-store" });
    for (const name of ["Content-Type", "Retry-After", "WWW-Authenticate"]) {
      const value = upstream.headers.get(name);
      if (value !== null) responseHeaders.set(name, value);
    }

    // Relay the payload and status without forwarding upstream cookies or cache directives.
    const responseBody =
      request.method === "HEAD" || [204, 205, 304].includes(upstream.status) ? null : upstream.body;
    return new Response(responseBody, { status: upstream.status, headers: responseHeaders });
  } catch (error) {
    return bffFailure(error, request.signal);
  }
}
