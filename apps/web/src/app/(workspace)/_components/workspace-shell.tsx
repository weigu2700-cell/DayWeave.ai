"use client";

import { useState, type ReactNode } from "react";
import Link from "next/link";
import { ChevronLeft, ChevronRight, MessageCircle, PanelsTopLeft, UserRound } from "lucide-react";
import LogoutButton from "../../../features/auth/components/logout-button";
import AppSidebar from "./app-sidebar";
import ThemeSettings from "./theme-settings";
import { useWorkspaceTheme } from "../../../providers/workspace-theme";
import { BrandMark } from "@/components/brand-mark";
import "./styles/workspace-glass.css";
import "./styles/workspace-desktop.css";
import "./styles/workspace-family.css";
import "./styles/workspace-monochrome.css";
import "./styles/workspace-preview.css";
import "./styles/workspace-system.css";
import "./styles/workspace-home.css";
import type { PublicUser } from "@/features/auth/types";
import { Button } from "@/components/ui/button";
import { usePathname } from "next/navigation";
import ChatView from "@/features/chat/components/chat-view";
import { TaskCreateDialog } from "@/features/tasks/components/task-create-dialog";
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { WorkspaceDateContext } from "./workspace-date";

export default function WorkspaceShell({
  children,
  user,
  chatEnabled,
}: {
  children: ReactNode;
  user?: PublicUser;
  chatEnabled: boolean;
}) {
  return (
    <WorkspaceContent user={user} chatEnabled={chatEnabled}>
      {children}
    </WorkspaceContent>
  );
}

function Brand() {
  return (
    <Link href="/home" className="dw-brand">
      <span className="dw-brand-mark">
        <BrandMark />
      </span>
      <span className="dw-label">
        <strong>有谱</strong>
        <small>DayWeave</small>
      </span>
    </Link>
  );
}

function WorkspaceContent({
  children,
  user,
  chatEnabled,
}: {
  children: ReactNode;
  user?: PublicUser;
  chatEnabled: boolean;
}) {
  const [expanded, setExpanded] = useState(true);
  const [selectedDate, setSelectedDate] = useState<string>();
  const { theme } = useWorkspaceTheme();
  const pathname = usePathname();
  const pageTitle =
    (
      {
        "/home": "我的一天",
        "/tasks": "全部任务",
        "/calendar": "日历",
        "/family": "家庭预览",
        "/finance": "记账预览",
        "/chat": "小谱",
      } as Record<string, string>
    )[pathname] ?? "工作台";

  return (
    <div
      data-theme={theme}
      className={`
      dw-workspace dw-desktop dw-family ${pathname === "/home" ? "dw-workspace-home" : ""}
      ${expanded ? "" : " dw-rail-collapsed"}
      `}
    >
      <aside className="dw-rail" aria-label="侧边栏">
        <Brand />
        <div className="planner-nav"><AppSidebar /></div>
        <div className="dw-rail-footer">
          {user && (
            <div
              className="dw-user-info flex items-center gap-2 px-2 py-1 text-xs text-muted-foreground"
              title={user.email}
            >
              <span className="grid size-6 shrink-0 place-items-center rounded-full bg-primary/15 text-[0.7rem] font-medium text-primary">
                {user.username.slice(0, 1).toUpperCase()}
              </span>
              <span className="dw-user-name truncate">{user.username}</span>
            </div>
          )}
          <div className="dw-rail-actions flex items-center gap-2">
            <LogoutButton />
            <ThemeSettings />
            <Button
              variant="ghost"
              size="icon"
              className="dw-collapse-toggle"
              onClick={() => setExpanded((value) => !value)}
              aria-label={expanded ? "收起侧边栏" : "展开侧边栏"}
              aria-expanded={expanded}
            >
              {expanded ? <ChevronLeft /> : <ChevronRight />}
            </Button>
          </div>
        </div>
      </aside>
      <div className="dw-workspace-body">
        <header className="dw-app-header">
          <div className="dw-app-header-label">
            <PanelsTopLeft size={15} aria-hidden="true" /> 工作台 <span aria-hidden="true">/</span> {pageTitle}
          </div>
          <div className="mobile-brand"><Brand /></div>
          <div className="dw-header-actions">
            <Sheet>
              <SheetTrigger render={<Button variant="outline" />}>
                <MessageCircle aria-hidden="true" /> 小谱
              </SheetTrigger>
              <SheetContent keepMounted className="dw-desktop-modal dw-glass-dialog dw-chat-drawer" aria-describedby={undefined}>
                <SheetTitle className="sr-only">小谱对话</SheetTitle>
                <ChatView enabled={chatEnabled} compact date={pathname === "/home" ? selectedDate : undefined} />
              </SheetContent>
            </Sheet>
            <TaskCreateDialog />
            <div className="mobile-account">
              <Sheet>
                <SheetTrigger render={<Button variant="ghost" size="icon" aria-label="账户与外观" />}><UserRound /></SheetTrigger>
                <SheetContent className="dw-desktop-modal dw-glass-dialog p-6" aria-describedby={undefined}>
                  <SheetTitle>账户与外观</SheetTitle>
                  <p>{user?.username}</p>
                  <div className="flex items-center gap-3"><ThemeSettings /><LogoutButton /></div>
                </SheetContent>
              </Sheet>
            </div>
          </div>
        </header>
        <div
          className="dw-workspace-columns dw-workspace-columns-chat"
        >
          <main id="workspace-main" className="dw-content">
            <WorkspaceDateContext.Provider value={setSelectedDate}>{children}</WorkspaceDateContext.Provider>
          </main>
        </div>
      </div>
    </div>
  );
}
