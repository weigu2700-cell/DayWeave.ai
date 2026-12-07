import type { AgentRunResponse } from "@/types/api";
import { getJSON, postJSON } from "@/lib/api/client";
import {
  isChatDate,
  maxMessageLength,
  type ChatMessage,
  type Conversation,
  type ConversationRunRequest,
} from "../types";

const TZ_OFFSET = "+08:00";

function zoned(date: string, hour: number, minute = 0): string {
  return `${date}T${String(hour).padStart(2, "0")}:${String(minute).padStart(2, "0")}:00${TZ_OFFSET}`;
}

function tomorrow(): string {
  return new Date(Date.now() + 8 * 3600_000 + 24 * 3600_000).toISOString().slice(0, 10);
}

export function planningFor(date: string | undefined): ConversationRunRequest["planning"] {
  const day = date && isChatDate(date) ? date : tomorrow();
  return {
    window: { start_at: zoned(day, 0), end_at: zoned(day, 23, 59) },
    availability: [
      { start_at: zoned(day, 9), end_at: zoned(day, 12) },
      { start_at: zoned(day, 14), end_at: zoned(day, 18) },
    ],
  };
}

export function listConversations(signal?: AbortSignal): Promise<Conversation[]> {
  return getJSON("/api/conversations", signal);
}

export function createConversation(title: string, signal: AbortSignal): Promise<Conversation> {
  return postJSON("/api/conversations", { title: Array.from(title).slice(0, 80).join("") }, signal);
}

export function listMessages(id: string, signal?: AbortSignal): Promise<ChatMessage[]> {
  return getJSON(`/api/conversations/${encodeURIComponent(id)}/messages`, signal);
}

export function sendChat(
  id: string,
  message: string,
  date: string | undefined,
  signal: AbortSignal,
): Promise<AgentRunResponse> {
  const body: ConversationRunRequest = {
    message: message.trim().slice(0, maxMessageLength),
    planning: planningFor(date),
  };
  return postJSON(`/api/conversations/${encodeURIComponent(id)}/runs`, body, signal);
}
