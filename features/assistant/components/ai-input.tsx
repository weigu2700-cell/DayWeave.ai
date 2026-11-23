"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowUp, Sparkles } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export default function AiInput() {
  const [inputValue, setInputValue] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key !== " " && e.code !== "Space") return;
      if (e.metaKey || e.ctrlKey || e.altKey) return;

      const target = e.target as HTMLElement | null;
      if (
        target?.isContentEditable ||
        ["INPUT", "TEXTAREA", "SELECT"].includes(target?.tagName ?? "")
      ) {
        return;
      }

      e.preventDefault();
      inputRef.current?.focus();
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, []);

  return (
    <section
      className="dw-glass-panel dw-composer rounded-full p-2"
      aria-label="小谱输入框"
    >
      <div className="relative">
        <Input
          ref={inputRef}
          value={inputValue}
          onChange={(e) => setInputValue(e.target.value)}
          placeholder="今天想要做什么？"
          aria-label="今天想要做什么"
          className="dw-glass-field h-12 rounded-full pr-14 pl-5 text-base sm:h-11"
        />
        <Button
          type="button"
          aria-label="发送"
          size="icon"
          className="dw-glass-primary absolute top-0.5 right-0.5 size-11 rounded-full text-white sm:size-10"
        >
          <ArrowUp className="size-4" />
        </Button>
      </div>
    </section>
  );
}
