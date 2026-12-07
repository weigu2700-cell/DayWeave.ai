"use client";

import { useCallback, useEffect, useId, useRef, useState, useSyncExternalStore } from "react";
import { Plus, RefreshCw } from "lucide-react";
import { BrandMark } from "@/components/brand-mark";
import { createConversation, listConversations, listMessages, sendChat } from "@/features/chat/api/chat-api";
import type { ChatMessage, Conversation } from "@/features/chat/types";
import { getRequestFailure } from "@/lib/api/errors";
import { Button } from "@/components/ui/button";
import AiInput from "./ai-input";
import { ChatMarkdown } from "./chat-markdown";

const CHANGE_EVENT = "dayweave-conversation-change";
const GUARD_PREFIX = "dayweave:chat:pending:";
type Guard = { before: number; pendingRunId?: string };
const fallbackGuards = new Map<string, Guard>();
let selectionVersion = 0;

function selectedFromUrl() {
  return new URL(window.location.href).searchParams.get("conversation");
}

function subscribeSelection(callback: () => void) {
  const onPopState = () => { selectionVersion += 1; callback(); };
  window.addEventListener("popstate", onPopState);
  window.addEventListener(CHANGE_EVENT, callback);
  return () => {
    window.removeEventListener("popstate", onPopState);
    window.removeEventListener(CHANGE_EVENT, callback);
  };
}

function selectConversation(id: string | null) {
  selectionVersion += 1;
  const url = new URL(window.location.href);
  if (id) url.searchParams.set("conversation", id);
  else url.searchParams.delete("conversation");
  window.history.replaceState(null, "", url);
  window.dispatchEvent(new Event(CHANGE_EVENT));
}

function readGuard(id: string): Guard | null {
  try {
    const value = sessionStorage.getItem(GUARD_PREFIX + id);
    if (value) {
      const parsed: unknown = JSON.parse(value);
      if (typeof parsed === "object" && parsed !== null && "before" in parsed && typeof parsed.before === "number")
        return parsed as Guard;
    }
  } catch {
    /* 无存储权限时仍保留本页保护。 */
  }
  return fallbackGuards.get(id) ?? null;
}

function writeGuard(id: string, guard: Guard | null) {
  if (guard) fallbackGuards.set(id, guard);
  else fallbackGuards.delete(id);
  try {
    if (guard) sessionStorage.setItem(GUARD_PREFIX + id, JSON.stringify(guard));
    else sessionStorage.removeItem(GUARD_PREFIX + id);
  } catch {
    /* 存储不可用时退回内存。 */
  }
  window.dispatchEvent(new Event(CHANGE_EVENT));
}

function reconcileGuard(id: string, messages: ChatMessage[]) {
  const guard = readGuard(id);
  if (!guard) return;
  const assistant = [...messages]
    .reverse()
    .find(
      (item) =>
        item.role === "assistant" &&
        (item.sequence > guard.before || (guard.pendingRunId && item.run_id === guard.pendingRunId)),
    );
  if (!assistant) return;
  if (assistant.run_status === "pending" && assistant.run_id && assistant.run_id !== guard.pendingRunId) {
    writeGuard(id, { ...guard, pendingRunId: assistant.run_id });
  } else if (["completed", "stopped", "failed"].includes(assistant.run_status ?? "")) {
    writeGuard(id, null);
  }
}

const runLabels: Record<string, string> = {
  pending: "正在处理",
  completed: "运行完成",
  stopped: "运行中止",
  failed: "运行失败",
};
const taskLabels: Record<string, string> = {
  created: "已创建",
  failed: "创建失败",
  unknown: "结果待确认",
  not_attempted: "未尝试",
};
const scheduleLabels: Record<string, string> = {
  succeeded: "排程已执行",
  failed: "排程失败",
  unknown: "排程结果待确认",
  not_attempted: "未尝试排程",
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function BusinessOutcome({ message }: { message: ChatMessage }) {
  if (!message.business_state) return null;
  const result = message.business_result;
  const creations = isRecord(result) && Array.isArray(result.creations) ? result.creations.filter(isRecord) : [];
  const scheduling = isRecord(result) && isRecord(result.scheduling) ? result.scheduling : null;
  const schedulingState = typeof scheduling?.state === "string" ? scheduling.state : "";
  const summaries = scheduling && Array.isArray(scheduling.summaries) ? scheduling.summaries.filter(isRecord) : [];
  return (
    <div className="mt-2 text-sm text-(--dw-muted)" aria-label="业务执行状态">
      <p>
        {message.business_state === "not_attempted"
          ? "业务操作未执行"
          : message.business_state === "unknown"
            ? "业务结果待确认，请先核对任务和日历"
            : "业务结果已记录"}
      </p>
      {creations.map((item, index) => (
        <p key={`${typeof item.task_id === "string" ? item.task_id : "result"}-${index}`}>
          {typeof item.title === "string" ? item.title : "任务"}：
          {typeof item.state === "string" ? (taskLabels[item.state] ?? "状态待确认") : "状态待确认"}
        </p>
      ))}
      {schedulingState && (
        <p>
          {scheduleLabels[schedulingState] ?? "排程状态待确认"}
          {schedulingState === "succeeded" ? "，请查看日历确认具体安排" : ""}
        </p>
      )}
      {summaries.map((item, index) => (
        <p key={`${typeof item.task_id === "string" ? item.task_id : "schedule"}-${index}`}>
          {item.coverage === "complete"
            ? "已完整安排"
            : item.coverage === "partial"
              ? "部分安排"
              : item.coverage === "unscheduled"
                ? "尚未安排"
                : "请查看日历"}
          {typeof item.unallocated_minutes === "number" ? `，剩余 ${item.unallocated_minutes} 分钟` : ""}
        </p>
      ))}
    </div>
  );
}

export default function ChatView({
  date,
  enabled,
  compact = false,
}: {
  date?: string;
  enabled: boolean;
  compact?: boolean;
}) {
  const conversationId = useSyncExternalStore(subscribeSelection, selectedFromUrl, () => null);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [loading, setLoading] = useState(false);
  const [loadedId, setLoadedId] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [creating, setCreating] = useState(false);
  const [requestTarget, setRequestTarget] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [listError, setListError] = useState("");
  const [, setGuardVersion] = useState(0);
  const titleId = useId();
  const syncVersion = useRef(0);
  const request = useRef<AbortController | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const follow = useRef(true);

  const refreshList = useCallback(async () => {
    if (!enabled) return;
    try {
      setConversations(await listConversations());
      setListError("");
    } catch {
      setListError("会话列表加载失败，可重新加载。");
    }
  }, [enabled]);

  const sync = useCallback(async (id: string, signal?: AbortSignal) => {
    const version = ++syncVersion.current;
    setLoading(true);
    try {
      const result = await listMessages(id, signal);
      if (version !== syncVersion.current || selectedFromUrl() !== id) return;
      setMessages(result);
      setLoadedId(id);
      reconcileGuard(id, result);
      setNotice(readGuard(id) ? "结果尚未确认，请稍后再次同步；不要重复发送。" : "");
    } catch (cause) {
      if (version !== syncVersion.current || selectedFromUrl() !== id) return;
      const failure = getRequestFailure(cause);
      setLoadedId(null);
      setNotice(
        failure?.status === 404 ? "会话不存在或无权访问。" : "同步失败，暂时无法确认服务端状态。请稍后再同步。",
      );
    } finally {
      if (version === syncVersion.current && selectedFromUrl() === id) setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    queueMicrotask(() => {
      if (active) void refreshList();
    });
    return () => {
      active = false;
    };
  }, [refreshList]);
  useEffect(() => {
    const update = () => setGuardVersion((value) => value + 1);
    window.addEventListener(CHANGE_EVENT, update);
    return () => window.removeEventListener(CHANGE_EVENT, update);
  }, []);
  useEffect(() => {
    let active = true;
    queueMicrotask(() => {
      if (!active) return;
      syncVersion.current += 1;
      setMessages([]);
      setLoadedId(null);
      setNotice("");
      setLoading(false);
      if (enabled && conversationId) void sync(conversationId);
    });
    return () => {
      active = false;
      syncVersion.current += 1;
    };
  }, [conversationId, enabled, sync]);
  useEffect(
    () => () => {
      request.current?.abort();
      syncVersion.current += 1;
    },
    [],
  );
  useEffect(() => {
    if (follow.current) end.current?.scrollIntoView({ block: "nearest" });
  }, [messages, sending]);

  const guard = conversationId ? readGuard(conversationId) : null;
  const visibleMessages = conversationId && loadedId === conversationId ? messages : [];
  const serverPending = visibleMessages.some(
    (message) => message.role === "assistant" && message.run_status === "pending",
  );
  const sendingHere = sending && requestTarget === conversationId;
  const blocked =
    loading || (conversationId !== null && conversationId !== loadedId) || !!guard || serverPending || sending;

  async function submit() {
    if (!enabled || blocked || (conversationId && readGuard(conversationId)) || request.current || !draft.trim())
      return;
    const text = draft.trim();
    const initialId = conversationId;
    const initialSelectionVersion = selectionVersion;
    let id = initialId;
    const controller = new AbortController();
    request.current = controller;
    setRequestTarget(initialId);
    setSending(true);
    setNotice("");
    try {
      if (!id) {
        setCreating(true);
        const created = await createConversation(text, controller.signal);
        setCreating(false);
        id = created.id;
        if (controller.signal.aborted || selectedFromUrl() !== initialId || selectionVersion !== initialSelectionVersion) {
          void refreshList();
          return;
        }
        setRequestTarget(id);
        selectConversation(id);
        void refreshList();
      }
      const before = initialId ? Math.max(0, ...messages.map((message) => message.sequence)) : 0;
      writeGuard(id, { before });
      setDraft("");
      follow.current = true;
      await sendChat(id, text, date, controller.signal);
      if (selectedFromUrl() === id) await sync(id, controller.signal);
      void refreshList();
    } catch (cause) {
      const failure = getRequestFailure(cause);
      if (id && failure && [400, 401, 403, 422, 503].includes(failure.status)) writeGuard(id, null);
      if (selectedFromUrl() === id || (!id && selectedFromUrl() === initialId)) {
        if (!id) setNotice("会话创建结果暂时无法确认，请同步会话列表后再选择。");
        else if (failure?.status === 409) setNotice("该会话已有运行，请同步消息后再操作。");
        else if (controller.signal.aborted) setNotice("已停止等待，服务端可能仍在处理。请同步消息确认。");
        else if (failure && [400, 401, 403, 422, 503].includes(failure.status)) {
          setDraft(text);
          setNotice(typeof failure.detail === "string" ? failure.detail : "请求未能开始，请检查输入。");
        } else setNotice("请求结果暂时无法确认，请同步消息；不要重复发送。");
      }
      void refreshList();
    } finally {
      if (request.current === controller) request.current = null;
      setCreating(false);
      setSending(false);
    }
  }

  return (
    <section
      className={
        compact
          ? "dw-chat-compact"
          : "mx-auto grid px-3 pt-4 pb-5 min-[761px]:px-[clamp(24px,3.1vw,48px)] min-[761px]:pt-7 min-[761px]:pb-11 min-h-[min(760px,83dvh)] max-w-[940px] grid-rows-[auto_minmax(0,1fr)_auto] text-(--dw-ink) max-[760px]:min-h-[72dvh]"
      }
      aria-labelledby={titleId}
    >
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-(--dw-line) pb-4">
        <div className="flex items-center gap-3">
          <span className="grid size-10.5 shrink-0 place-items-center rounded-(--dw-control-radius) bg-(--dw-action-soft) text-(--dw-primary)">
            <BrandMark />
          </span>
          <div>
            <h1 id={titleId} className="text-[25px] font-[650]">
              小谱
            </h1>
            {date && (
              <p className="text-xs text-(--dw-muted)">
                日期上下文 <time dateTime={date}>{date}</time>
              </p>
            )}
          </div>
        </div>
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <label className="sr-only" htmlFor={`${titleId}-conversation`}>
            历史会话
          </label>
          <select
            id={`${titleId}-conversation`}
            aria-label="历史会话"
            disabled={creating}
            value={conversationId ?? ""}
            onChange={(event) => selectConversation(event.target.value || null)}
            className="max-w-44 min-w-0 rounded-md border border-(--dw-line) bg-(--dw-surface) px-2 py-2 text-sm"
          >
            <option value="">新对话</option>
            {conversationId && !conversations.some((item) => item.id === conversationId) && (
              <option value={conversationId}>当前会话</option>
            )}
            {conversations.map((item) => (
              <option key={item.id} value={item.id}>
                {item.title} · {new Date(item.updated_at).toLocaleString("zh-CN")}
              </option>
            ))}
          </select>
          <Button variant="outline" size="icon" aria-label="刷新会话列表" onClick={() => void refreshList()}>
            <RefreshCw aria-hidden="true" />
          </Button>
          <Button
            variant="outline"
            disabled={creating}
            onClick={() => {
              selectConversation(null);
              setDraft("");
            }}
          >
            <Plus aria-hidden="true" /> 新对话
          </Button>
        </div>
      </header>
      <div
        className="max-h-[61dvh] min-w-0 overflow-auto py-5.5 max-[760px]:max-h-[55dvh]"
        onScroll={(event) => {
          const thread = event.currentTarget;
          follow.current = thread.scrollHeight - thread.scrollTop - thread.clientHeight < 96;
        }}
      >
        {listError && (
          <p role="alert" className="mb-3 text-sm text-destructive">
            {listError}{" "}
            <button type="button" className="underline" onClick={() => void refreshList()}>
              重新加载
            </button>
          </p>
        )}
        {loading && (
          <p role="status" className="text-(--dw-muted)">
            正在同步会话…
          </p>
        )}
        {!loading && visibleMessages.length === 0 && !notice && (
          <div className="mx-auto my-[clamp(18px,9vh,100px)] max-w-lg">
            <h2
              className={
                compact ? "text-xl font-semibold" : "text-[clamp(26px,4vw,38px)] font-[650] tracking-[-0.04em]"
              }
            >
              今天想安排什么？
            </h2>
            <p className="mt-2.5 mb-4.5 text-(--dw-muted)">
              {enabled ? "说说要做的事，小谱可以帮你拆分步骤、估算时间和整理优先级。" : "小谱的对话服务尚未启用。"}
            </p>
            {enabled && (
              <Button variant="outline" onClick={() => setDraft("帮我把一件大任务拆成几步，并给每一步估算时间。")}>
                拆分一件大任务
              </Button>
            )}
          </div>
        )}
        {visibleMessages.length > 0 && (
          <ol aria-label="对话消息" aria-live="polite" className="grid gap-5.5">
            {visibleMessages.map((message) => (
              <li
                key={message.id}
                data-role={message.role}
                className="min-w-0 data-[role=user]:max-w-[min(85%,38rem)] data-[role=user]:justify-self-end data-[role=user]:rounded-2xl data-[role=user]:bg-(--dw-action-soft) data-[role=user]:px-4 data-[role=user]:py-3"
              >
                <span className="mb-1.25 block text-[13px] font-[650] text-(--dw-primary)">
                  {message.role === "assistant" ? "小谱" : "你"}
                </span>
                {message.role === "assistant" && message.run_status && (
                  <p className="text-xs text-(--dw-muted)">{runLabels[message.run_status] ?? "运行状态待确认"}</p>
                )}
                {message.content && (
                  <>{message.role === "assistant" ? <ChatMarkdown content={message.content} /> : <p className="leading-[1.7] whitespace-pre-wrap wrap-anywhere">{message.content}</p>}</>
                )}
                {message.role === "assistant" && <BusinessOutcome message={message} />}
              </li>
            ))}
          </ol>
        )}
        {sendingHere && (
          <p className="mt-3.5 text-(--dw-muted)" role="status">
            正在等待服务端回复…
          </p>
        )}
        {sending && !sendingHere && <p className="mt-3.5 text-(--dw-muted)" role="status">另一个会话仍在等待响应。</p>}
        {(notice || guard || serverPending) && (
          <div className="mt-3.5 text-(--dw-muted)">
            <p role="status">
              {notice || (serverPending ? "服务端仍在处理，请稍后同步。" : "运行结果待确认，请同步消息。")}
            </p>
            {conversationId && (
              <Button
                variant="outline"
                size="sm"
                className="mt-2"
                disabled={loading}
                onClick={() => void sync(conversationId)}
              >
                <RefreshCw aria-hidden="true" /> 同步消息
              </Button>
            )}
            {!conversationId && (
              <Button variant="outline" size="sm" className="mt-2" onClick={() => void refreshList()}>
                <RefreshCw aria-hidden="true" /> 同步会话列表
              </Button>
            )}
          </div>
        )}
        <div ref={end} />
      </div>
      <div>
        <AiInput
          draft={draft}
          enabled={enabled}
          pending={sendingHere}
          blocked={blocked}
          onChange={setDraft}
          onSend={submit}
          onStop={() => request.current?.abort()}
        />
        {enabled && (
          <p className="mx-1 mt-1.5 text-xs text-(--dw-muted)">停止等待不会撤销已执行的操作；可同步消息确认结果。</p>
        )}
      </div>
    </section>
  );
}
