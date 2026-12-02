"use client";

import { useRef } from "react";
import { getRequestFailure } from "@/lib/api/errors";
import { requestErrorMessage } from "@/lib/api/request-error-message";
import { createTaskAndSchedule } from "../api/tasks-api";
import type { TaskCreateInput } from "../types";

export function useTaskCreation() {
  const lastAttempt = useRef<{ fingerprint: string; key: string } | null>(null);

  return async (input: TaskCreateInput) => {
    const fingerprint = JSON.stringify(input);
    if (lastAttempt.current?.fingerprint !== fingerprint) {
      lastAttempt.current = { fingerprint, key: crypto.randomUUID() };
    }

    const result = await createTaskAndSchedule(input, lastAttempt.current.key);
    if (!result?.task_id || !result.scheduling) {
      throw new Error("任务创建响应不完整");
    }
    lastAttempt.current = null;
    return result;
  };
}

export function creationFailureMessage(cause: unknown): string {
  const failure = getRequestFailure(cause);
  if (!failure || failure.status >= 500 || failure.status === 499) {
    return "暂时无法确认任务是否已创建。核对任务列表后，可使用相同内容重试。";
  }
  if (Array.isArray(failure.detail)) {
    return failure.detail.map((field: { msg?: string }) => field.msg ?? "字段格式不正确").join("；");
  }
  return requestErrorMessage(cause);
}
