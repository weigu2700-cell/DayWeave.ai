import type { AgentRunRequest, AgentRunResponse } from "@/types/api";
import { postJSON } from "@/lib/api/client";
import { isChatDate, maxMessageLength, type ChatMessage } from "../types";

const TZ_OFFSET = "+08:00";

function zoned(date: string, hour: number, minute = 0): string {
  const hh = String(hour).padStart(2, "0");
  const mm = String(minute).padStart(2, "0");
  return `${date}T${hh}:${mm}:00${TZ_OFFSET}`;
}

function tomorrow(): string {
  return new Date(Date.now() + 8 * 3600_000 + 24 * 3600_000).toISOString().slice(0, 10);
}

function planningFor(date: string | undefined): AgentRunRequest["planning"] {
  const day = date && isChatDate(date) ? date : tomorrow();
  return {
    window: { start_at: zoned(day, 0), end_at: zoned(day, 23, 59) },
    availability: [
      { start_at: zoned(day, 9), end_at: zoned(day, 12) },
      { start_at: zoned(day, 14), end_at: zoned(day, 18) },
    ],
  };
}

export function sendChat(
  history: ChatMessage[],
  date: string | undefined,
  signal: AbortSignal,
): Promise<AgentRunResponse> {
  const message =
    [...history]
      .reverse()
      .find((item) => item.role === "user")
      ?.content.trim() ?? "";

  if (!message) {
    return Promise.reject(new Error("请输入消息。"));
  }

  const body: AgentRunRequest = {
    message: message.slice(0, maxMessageLength),
    planning: planningFor(date),
  };

  return postJSON<AgentRunResponse>("/api/chat", body, signal);
}

export function agentReplyText(result: AgentRunResponse): string {
  const text = result.text?.trim();
  if (text) return text;

  const creations = result.business_result?.creations;

  if (Array.isArray(creations)) {
    if (result.business_state === "unknown") {
      return "任务创建已发起，部分结果待确认，请到日历核对。";
    }

    if (creations.length > 0) {
      return `已创建并安排 ${creations.length} 个任务。`;
    }
  }
  return "已完成本次请求，但没有生成回复文本。";
}
