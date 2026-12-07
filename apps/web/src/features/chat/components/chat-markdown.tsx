"use client";

import { Children, isValidElement, useState, type ReactNode } from "react";
import Markdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { Check, Copy } from "lucide-react";
import "./chat-markdown.css";

function textFromNode(node: ReactNode): string {
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (isValidElement<{ children?: ReactNode }>(node)) return textFromNode(node.props.children);
  return Children.toArray(node).map(textFromNode).join("");
}

function CodeBlock({ children }: { children?: ReactNode }) {
  const [copyState, setCopyState] = useState<"idle" | "copied" | "error">("idle");
  const code = textFromNode(children);

  async function copy() {
    try {
      if (!navigator.clipboard?.writeText) throw new Error("clipboard unavailable");
      await navigator.clipboard.writeText(code);
      setCopyState("copied");
    } catch {
      setCopyState("error");
    }
  }

  return (
    <div className="dw-markdown-code">
      <div className="dw-markdown-code-toolbar">
        <span>代码</span>
        <button type="button" onClick={() => void copy()} aria-label="复制代码">
          {copyState === "copied" ? <Check size={14} aria-hidden="true" /> : <Copy size={14} aria-hidden="true" />}
          {copyState === "copied" ? "已复制" : "复制"}
        </button>
      </div>
      <pre tabIndex={0}>{children}</pre>
      {copyState === "error" && <p role="status">复制不可用，请手动选择代码。</p>}
    </div>
  );
}

// 模型文本只能映射到这里声明的组件，不能直接执行 HTML 或 JavaScript。
const components: Components = {
  pre: ({ children }) => <CodeBlock>{children}</CodeBlock>,
  table: ({ children }) => (
    <div className="dw-markdown-table" role="region" aria-label="可横向滚动的表格" tabIndex={0}>
      <table>{children}</table>
    </div>
  ),
  a: ({ href, children, title }) => {
    const external = typeof href === "string" && /^https?:\/\//i.test(href);
    return (
      <a
        href={href || undefined}
        title={title}
        target={external ? "_blank" : undefined}
        rel={external ? "noopener noreferrer" : undefined}
      >
        {children}
      </a>
    );
  },
  img: ({ src, alt }) => (
    <span className="dw-markdown-image">
      {alt || "图片"}
      {typeof src === "string" && src ? (
        <>
          （
          <a href={src} target="_blank" rel="noopener noreferrer">
            打开图片
          </a>
          ）
        </>
      ) : null}
    </span>
  ),
};

export function ChatMarkdown({ content }: { content: string }) {
  return (
    <div className="dw-chat-markdown">
      <Markdown skipHtml remarkPlugins={[remarkGfm]} components={components}>
        {content}
      </Markdown>
    </div>
  );
}
