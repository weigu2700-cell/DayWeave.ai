export type ChatMessage = { role: "user" | "assistant"; content: string };

export const maxMessageLength = 2000;

export const maxHistoryMessages = 11;

export function isChatDate(value: unknown): value is string {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const date = new Date(value);
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === value;
}
