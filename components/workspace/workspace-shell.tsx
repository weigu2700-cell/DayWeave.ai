"use client";

import { useState, type ReactNode } from "react";
import { Flower2, Menu } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import AppSidebar from "./app-sidebar";
import { WorkspaceThemeProvider, useWorkspaceTheme } from "./workspace-theme";
import "./workspace-glass.css";

function Brand() {
  return (
    <div className="flex items-center gap-3 px-3 py-5">
      <Flower2 className="size-8 dw-text-accent" strokeWidth={1.5} />
      <div>
        <p className="text-xl font-semibold tracking-widest text-zinc-900">有谱</p>
        <p className="mt-0.5 text-[11px] tracking-widest text-zinc-500">DayWeave</p>
      </div>
    </div>
  );
}

export default function WorkspaceShell({ children }: { children: ReactNode }) {
  return <WorkspaceThemeProvider><WorkspaceContent>{children}</WorkspaceContent></WorkspaceThemeProvider>;
}

function WorkspaceContent({ children }: { children: ReactNode }) {
  const { theme } = useWorkspaceTheme();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  return (
    <div data-theme={theme} className="dw-workspace flex gap-2 min-h-dvh min-w-0 text-zinc-800 lg:h-dvh lg:overflow-hidden p-2">
      {/* 桌面端侧边栏 */}
      <aside className="
      	dw-glass-panel dw-sidebar hidden w-60 shrink-0 flex-col gap-6
        px-4 py-3 rounded-[28px] lg:flex">
        <Brand />
        <AppSidebar />
        <p className="dw-glass-divider border-t px-3 py-4 text-xs leading-6 text-zinc-500">
          大小事慢慢安排，
          <br />
          日子就能从容一点。
        </p>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        {/* 移动端顶栏 */}
        <div className="dw-glass-panel flex min-h-16 items-center gap-3 rounded-full px-4 lg:hidden">
          <Sheet open={sidebarOpen} onOpenChange={setSidebarOpen}>
            <SheetTrigger
              render={<Button variant="ghost" size="icon" className="dw-glass-quiet" aria-label="打开菜单" />}
            >
              <Menu className="size-5" />
            </SheetTrigger>
            <SheetContent data-theme={theme} side="left" className="dw-glass-sheet w-72 gap-5 p-3">
              <SheetHeader>
                <SheetTitle className="dw-text-accent">有谱 DayWeave</SheetTitle>
                <SheetDescription>工作区导航</SheetDescription>
              </SheetHeader>
              <AppSidebar />
            </SheetContent>
          </Sheet>
          <span className="text-sm font-medium dw-text-accent">
            有谱 · 生活工作区
          </span>
        </div>

        <main className="min-w-0 flex-1 px-4 py-5 lg:overflow-y-auto lg:px-8 lg:py-7 xl:px-10">
          {children}
        </main>
      </div>
    </div>
  );
}
