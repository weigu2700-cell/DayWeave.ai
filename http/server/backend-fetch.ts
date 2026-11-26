
import "server-only";

import { getSessionToken } from "@/http/server/session";

type BackendFetchOptions = RequestInit & {
  auth?: boolean;
  timeoutMs?: number;
};

export class BackendRequestError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "BackendRequestError";
  }
}

/**
 * 校验并构建后端请求地址。
 * 防止认证凭证被发送到非预期服务。
 */
function resolveBackendUrl(path: string): URL {
  const baseUrl = process.env.FASTAPI_BASE_URL;

  if (!baseUrl) {
    throw new BackendRequestError(
      500,
      "后端地址未配置",
    );
  }

  let base: URL;

  try {
    base = new URL(baseUrl);
  } catch {
    throw new BackendRequestError(
      500,
      "后端地址配置错误",
    );
  }

  if (
    !["http:", "https:"].includes(base.protocol) ||
    base.username ||
    base.password
  ) {
    throw new BackendRequestError(
      500,
      "后端地址配置错误",
    );
  }

  if (!path.startsWith("/api/v1/")) {
    throw new BackendRequestError(400, "请求路径不合法");
  }

  let url: URL;

  try {
    url = new URL(path, base);
  } catch {
    throw new BackendRequestError(400, "请求路径不合法");
  }

  if (
    url.origin !== base.origin ||
    !url.pathname.startsWith("/api/v1/")
  ) {
    throw new BackendRequestError(400, "请求路径不合法");
  }

  return url;
}

/**
 * Next.js 服务端统一后端请求工具。
 */
export async function backendFetch(
  path: string,
  options: BackendFetchOptions = {},
): Promise<Response> {
  const {
    auth = true,
    timeoutMs = 10_000,
    signal: callerSignal,
    ...fetchOptions
  } = options;

  const url = resolveBackendUrl(path);

  const headers = new Headers(fetchOptions.headers);

  headers.delete("Authorization");
  headers.delete("Cookie");

  if (auth) {
    const token = await getSessionToken();

    if (!token) {
      throw new BackendRequestError(401, "未登录");
    }

    headers.set("Authorization", `Bearer ${token}`);
  }

  if (
    !Number.isSafeInteger(timeoutMs) ||
    timeoutMs <= 0 ||
    timeoutMs > 2_147_483_647
  ) {
    throw new BackendRequestError(
      500,
      "请求超时配置不合法",
    );
  }

  const timeoutSignal = AbortSignal.timeout(timeoutMs);

  const signal = callerSignal
    ? AbortSignal.any([
        callerSignal,
        timeoutSignal,
      ])
    : timeoutSignal;

  try {
    return await fetch(url.toString(), {
      ...fetchOptions,
      headers,
      cache: "no-store",
      redirect: "error",
      signal,
    });
  } catch (error) {
    if (signal.aborted) {
      if (
        timeoutSignal.aborted &&
        signal.reason === timeoutSignal.reason
      ) {
        throw new BackendRequestError(
          504,
          "后端服务请求超时",
        );
      }

      throw signal.reason;
    }

    throw new BackendRequestError(
      502,
      "无法连接后端服务",
    );
  }
}
