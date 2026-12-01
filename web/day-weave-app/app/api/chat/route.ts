import { getCurrentUserResult } from "@/features/auth/server/current-user";
import { isChatDate, maxHistoryMessages, maxMessageLength, type ChatMessage } from "@/features/chat/types";
import { bffAccessError, bffError } from "@/lib/api/server/bff";
import { isChatConfigured, requestChat } from "@/features/chat/server/openai-chat";

function isMessage(value: unknown): value is ChatMessage {
  if (!value || typeof value !== "object" || !("role" in value) || !("content" in value)) return false;
  if (value.role !== "user" && value.role !== "assistant") return false;
  const limit = value.role === "user" ? maxMessageLength : 8000;
  return typeof value.content === "string" && Boolean(value.content.trim()) && value.content.length <= limit;
}

export async function POST(request: Request) {
  const accessError = bffAccessError(request);
  if (accessError) return accessError;
  const viewer = await getCurrentUserResult();
  if (!viewer.ok) return bffError(503, "登录服务暂不可用，请稍后重试。");
  if (!viewer.user) return bffError(401, "请重新登录后继续对话。");
  if (!isChatConfigured()) return bffError(503, "小谱尚未配置对话服务。");

  let body: unknown;
  try {
    const raw = await request.text();
    if (raw.length > 65_536) return bffError(413, "对话内容过长，请开始一段新对话。");
    body = JSON.parse(raw);
  } catch {
    return bffError(400, "无法读取对话请求。");
  }
  if (
    !body ||
    typeof body !== "object" ||
    !("messages" in body) ||
    !Array.isArray(body.messages) ||
    body.messages.length > maxHistoryMessages ||
    !body.messages.every(isMessage) ||
    body.messages.at(-1)?.role !== "user"
  ) {
    return bffError(422, "请发送一条有效消息。");
  }
  const date = "date" in body ? body.date : undefined;
  if (date !== undefined && !isChatDate(date)) return bffError(422, "所选日期无效。");
  const input = body.messages.map(({ role, content }) => ({ role, content }));
  const timeout = AbortSignal.timeout(45_000);
  try {
    const reply = await requestChat(input, date, AbortSignal.any([request.signal, timeout]));
    if (reply.status === 429) return bffError(429, "小谱当前请求较多，请稍后重试。");
    if (reply.status === 502) return bffError(502, "小谱暂时无法回复，请重试。");
    return Response.json({ text: reply.text }, { headers: { "Cache-Control": "no-store" } });
  } catch {
    if (request.signal.aborted) return bffError(499, "请求已停止。");
    if (timeout.aborted) return bffError(504, "等待回复超时，请重试。");
    return bffError(502, "小谱暂时无法回复，请重试。");
  }
}
