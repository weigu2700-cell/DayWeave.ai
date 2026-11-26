import "server-only";

import { cache } from "react";

import type { PublicUser } from "./types";
import { BackendRequestError, backendFetch } from "@/http/server/backend-fetch";
import { getSessionToken } from "@/http/server/session";

function isPublicUser(value: unknown): value is PublicUser {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    return false;
  }

  const { id, username, email } = value as Record<string, unknown>;
  return typeof id === "string" && typeof username === "string" && typeof email === "string";
}

export const getCurrentUser = cache(async (): Promise<PublicUser | null> => {
  if (!(await getSessionToken())) return null;

  let response: Response;
  try {
    response = await backendFetch("/api/v1/auth/me");
  } catch (error) {
    if (error instanceof BackendRequestError && error.status === 401) {
      return null;
    }
    throw error;
  }

  if (response.status === 401) return null;
  if (!response.ok) {
    throw new BackendRequestError(response.status, "获取用户信息失败");
  }

  let data: unknown;
  try {
    data = await response.json();
  } catch {
    throw new BackendRequestError(502, "认证服务响应异常");
  }

  if (!isPublicUser(data)) {
    throw new BackendRequestError(502, "认证服务响应异常");
  }

  return data;
});

/**
 * 读取当前用户，并把服务异常转换为可判定的结果，供页面层展示服务异常界面。
 */
export async function getCurrentUserResult(): Promise<{ ok: true; user: PublicUser | null } | { ok: false }> {
  try {
    return { ok: true, user: await getCurrentUser() };
  } catch {
    return { ok: false };
  }
}
