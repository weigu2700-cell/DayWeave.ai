import { postJSON } from "@/lib/api/client";
import { maxHistoryMessages, type ChatMessage } from "../types";

export function sendChat(messages: ChatMessage[], date: string | undefined, signal: AbortSignal) {
  return postJSON<{ text: string }>("/api/chat", { messages: messages.slice(-maxHistoryMessages), date }, signal);
}
