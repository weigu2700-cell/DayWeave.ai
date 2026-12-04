"use client";

import { useEffect, useId, useRef, useState } from "react";
import { Plus, RotateCcw } from "lucide-react";
import { BrandMark } from "@/components/brand-mark";
import { agentReplyText, sendChat } from "@/features/chat/api/chat-api";
import type { ChatMessage } from "@/features/chat/types";
import { getRequestFailure } from "@/lib/api/errors";
import { Button } from "@/components/ui/button";
import AiInput from "./ai-input";

export default function ChatView({ date, enabled, compact = false }: { date?: string; enabled: boolean; compact?: boolean }) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const titleId = useId();
  const [draft, setDraft] = useState("");
  const [status, setStatus] = useState<"idle" | "pending" | "error" | "stopped">("idle");
  const [error, setError] = useState("");
  const request = useRef<AbortController | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const follow = useRef(true);
  useEffect(() => () => request.current?.abort(), []);

  useEffect(() => {
    if (follow.current) end.current?.scrollIntoView({ block: "nearest" });
  }, [messages, status]);

  async function ask(history: ChatMessage[]) {
    if (!enabled || request.current) return;
    const controller = new AbortController();
    request.current = controller;
    setStatus("pending");
    setError("");
    try {
      const result = await sendChat(history, date, controller.signal);
      if (controller.signal.aborted) return;
      setMessages([...history, { role: "assistant", content: agentReplyText(result).slice(0, 8000) }]);
      setStatus("idle");
    } catch (cause) {
      if (controller.signal.aborted) return;
      const failure = getRequestFailure(cause);
      setError(typeof failure?.detail === "string" ? failure.detail : "未收到回复，请重试。");
      setStatus("error");
    } finally {
      if (request.current === controller) request.current = null;
    }
  }

  function submit() {
    if (!enabled || request.current || !draft.trim()) return;
    const history: ChatMessage[] = [...messages, { role: "user", content: draft.trim() }];
    follow.current = true;
    setDraft("");
    setMessages(history);
    void ask(history);
  }

  function stop() {
    request.current?.abort();
    request.current = null;
    setStatus("stopped");
  }

  return (
    <section
      className={`${compact ? "dw-chat-compact" : "mx-auto grid px-3 pt-4 pb-5 min-[761px]:px-[clamp(24px,3.1vw,48px)] min-[761px]:pt-7 min-[761px]:pb-11 min-h-[min(760px,83dvh)] max-w-[940px] grid-rows-[auto_minmax(0,1fr)_auto] text-(--dw-ink) max-[760px]:min-h-[72dvh]"}`}
      aria-labelledby={titleId}
    >
      <header className="flex items-center justify-between gap-3 border-b border-(--dw-line) pb-4">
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
        <Button
          variant="outline"
          onClick={() => {
            stop();
            setMessages([]);
            setDraft("");
            setError("");
            setStatus("idle");
          }}
          disabled={!messages.length && !draft}
        >
          <Plus aria-hidden="true" /> 新对话
        </Button>
      </header>
      <div
        className="max-h-[61dvh] min-w-0 overflow-auto py-5.5 max-[760px]:max-h-[55dvh]"
        onScroll={(event) => {
          const thread = event.currentTarget;
          follow.current = thread.scrollHeight - thread.scrollTop - thread.clientHeight < 96;
        }}
      >
        {messages.length === 0 ? (
          <div className="mx-auto my-[clamp(18px,9vh,100px)] max-w-lg">
            <h2 className={compact ? "text-xl font-semibold" : "text-[clamp(26px,4vw,38px)] font-[650] tracking-[-0.04em]"}>今天想安排什么？</h2>
            <p className="mt-2.5 mb-4.5 text-(--dw-muted)">
              {enabled ? "说说要做的事，小谱可以帮你拆分步骤、估算时间和整理优先级。" : "小谱的对话服务尚未启用。"}
            </p>
            {enabled && (
              <Button variant="outline" onClick={() => setDraft("帮我把一件大任务拆成几步，并给每一步估算时间。")}>
                拆分一件大任务
              </Button>
            )}
          </div>
        ) : (
          <ol aria-label="对话消息" aria-live="polite" className="grid gap-5.5">
            {messages.map((message, index) => (
              <li
                key={index}
                data-role={message.role}
                className="min-w-0 data-[role=user]:max-w-[min(85%,38rem)] data-[role=user]:justify-self-end data-[role=user]:rounded-2xl data-[role=user]:bg-(--dw-action-soft) data-[role=user]:px-4 data-[role=user]:py-3"
              >
                <span className="mb-1.25 block text-[13px] font-[650] text-(--dw-primary)">
                  {message.role === "assistant" ? "小谱" : "你"}
                </span>
                <p className="leading-[1.7] whitespace-pre-wrap wrap-anywhere">{message.content}</p>
              </li>
            ))}
          </ol>
        )}
        {status === "pending" && (
          <p className="mt-3.5 text-(--dw-muted)" role="status">
            小谱正在回复…
          </p>
        )}
        {(status === "error" || status === "stopped") && (
          <div className="mt-3.5 text-(--dw-muted)">
            <p role={status === "error" ? "alert" : "status"} className="[[role=alert]]:text-destructive">
              {status === "error" ? error : "已停止本次回复。"}
            </p>
            <Button variant="outline" size="sm" className="mt-2" onClick={() => void ask(messages)}>
              <RotateCcw aria-hidden="true" /> 重试
            </Button>
          </div>
        )}
        <div ref={end} />
      </div>
      <div>
        <AiInput
          draft={draft}
          enabled={enabled}
          pending={status === "pending"}
          onChange={setDraft}
          onSend={submit}
          onStop={stop}
        />
        {enabled && (
          <p className="mx-1 mt-1.5 text-xs text-(--dw-muted)">
            消息将发送给小谱，可在对话中创建任务并自动排程。当前对话保存在此页面。
          </p>
        )}
      </div>
    </section>
  );
}
