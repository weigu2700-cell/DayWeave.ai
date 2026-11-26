import { ApiError } from "@/http/browser";

export function getRequestFailure(cause: unknown): { status: number; detail: unknown } | undefined {
  if (cause instanceof ApiError) return { status: cause.status, detail: cause.detail };
}
