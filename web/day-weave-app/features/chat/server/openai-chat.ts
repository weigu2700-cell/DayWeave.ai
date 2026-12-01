import "server-only";

import type { ChatMessage } from "../types";

type OutputPart = { type?: string; text?: string; refusal?: string };
type ModelResponse = { output?: { type?: string; content?: OutputPart[] }[] };

export function isChatConfigured() {
  return Boolean(process.env.OPENAI_API_KEY?.trim() && process.env.OPENAI_CHAT_MODEL?.trim());
}

export function canUseChat() {
  return process.env.NODE_ENV === "development" && isChatConfigured();
}

export async function requestChat(messages: ChatMessage[], date: string | undefined, signal: AbortSignal) {
  const instructions = [
    "你是有谱 DayWeave 的小谱助手。用用户的语言，给出简明、可操作的任务整理和时间规划建议。",
    "你无法读取或更改用户的任务与日历。不要声称已执行任何操作，也不要编造已有安排。",
    "使用便于阅读的纯文本和短列表，必要时询问缺失的信息。",
    date ? `用户从工作台选中的日期为 ${date}。仅在与问题相关时使用。` : "",
  ].join("\n");
  const response = await fetch("https://api.openai.com/v1/responses", {
    method: "POST",
    headers: { Authorization: `Bearer ${process.env.OPENAI_API_KEY?.trim()}`, "Content-Type": "application/json" },
    body: JSON.stringify({
      model: process.env.OPENAI_CHAT_MODEL?.trim(),
      input: messages,
      instructions,
      store: false,
      max_output_tokens: 1400,
    }),
    cache: "no-store",
    redirect: "error",
    signal,
  });
  if (response.status === 429) return { status: 429 } as const;
  if (!response.ok) return { status: 502 } as const;

  const data: ModelResponse = await response.json();
  const text = data.output
    ?.filter((item) => item.type === "message")
    .flatMap((item) => item.content ?? [])
    .map((part) => (part.type === "output_text" ? part.text : part.type === "refusal" ? part.refusal : undefined))
    .filter(Boolean)
    .join("\n")
    .trim();
  return text ? ({ status: 200, text } as const) : ({ status: 502 } as const);
}
