"use client";

import Link from "next/link";
import { LayoutGrid } from "lucide-react";

import { useScrollFade } from "@/lib/use-scroll-fade";

export default function AppSidebar() {
  const { ref, style } = useScrollFade<HTMLElement>();

  return (
    <nav
      ref={ref}
      aria-label="工作区导航"
      className="
        min-h-0 flex-1 overflow-y-auto px-1 [-ms-overflow-style:none]
        scrollbar-none [&::-webkit-scrollbar]:hidden
      "
      style={style}
    >
      <p className="mb-3 px-3 text-xs font-medium tracking-wide text-zinc-500">
        工作区
      </p>
      <ul className="space-y-1">
        {Array.from({ length: 10 }, (_, index) => String(index + 1)).map((item) => (
          <li key={item}>
            <Link
              href={`/workspace/${item}`}
              className="
                dw-glass-nav flex min-h-11 items-center gap-3 rounded-full px-3 py-2 lg:min-h-10
                text-sm text-zinc-600 transition-colors
                focus-visible:outline-2 focus-visible:outline-offset-2 dw-theme-focus
              "
            >
              <LayoutGrid className="size-4 text-zinc-400" aria-hidden="true" />
              <span>工作区 {item.padStart(2, "0")}</span>
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
