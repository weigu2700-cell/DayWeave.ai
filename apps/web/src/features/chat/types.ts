import type { components } from "@dayweave/api-client/schema";

export type Conversation = components["schemas"]["ConversationList"];

export type ChatMessage = components["schemas"]["MessageRead"];

export type ConversationRunRequest = components["schemas"]["ConversationRunRequest"];

export const maxMessageLength = 2000;

export function isChatDate(value: unknown): value is string {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const date = new Date(value);
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === value;
}
