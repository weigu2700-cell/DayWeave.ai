"use client";

import { ArrowUp, Square } from "lucide-react";
import { Button } from "@/components/ui/button";
import { maxMessageLength } from "@/features/chat/types";

type Props = {
  draft: string;
  enabled: boolean;
  pending: boolean;
  blocked?: boolean;
  onChange: (value: string) => void;
  onSend: () => void;
  onStop: () => void;
};

export default function AiInput({ draft, enabled, pending, blocked = false, onChange, onSend, onStop }: Props) {
  return (
    <form
      className="flex items-end gap-2.5 rounded-(--dw-radius) border border-(--dw-line) bg-(--dw-surface) p-2.5 shadow-(--dw-shadow)"
      onSubmit={(event) => {
        event.preventDefault();
        onSend();
      }}
    >
      <textarea
        className="
          max-h-[28dvh] min-w-0 flex-1 resize-y
          rounded-lg p-2 text-base focus-visible:outline-2
          focus-visible:outline-offset-3 focus-visible:outline-(--dw-focus)
        "
        aria-label="发消息给小谱"
        placeholder={enabled ? "发消息给小谱…" : "对话服务暂不可用"}
        disabled={!enabled}
        value={draft}
        rows={2}
        maxLength={maxMessageLength}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing && event.keyCode !== 229) {
            event.preventDefault();
            onSend();
          }
        }}
      />
      {pending ? (
        <Button
          type="button"
          size="icon"
          className="size-11 shrink-0 bg-(--dw-primary) text-primary-foreground hover:bg-(--dw-primary)/90"
          onClick={onStop}
          aria-label="停止回复"
        >
          <Square aria-hidden="true" />
        </Button>
      ) : (
        <Button
          type="submit"
          size="icon"
          className="size-11 shrink-0 bg-(--dw-primary) text-primary-foreground hover:bg-(--dw-primary)/90"
          disabled={!enabled || blocked || !draft.trim()}
          aria-label="发送消息"
        >
          <ArrowUp aria-hidden="true" />
        </Button>
      )}
    </form>
  );
}
