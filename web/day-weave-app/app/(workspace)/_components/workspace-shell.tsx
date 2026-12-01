"use client";

import { useState, type ReactNode } from "react";
import Link from "next/link";
import { ChevronLeft, ChevronRight, Flower2 } from "lucide-react";
import LogoutButton from "../../../features/auth/components/logout-button";
import AppSidebar from "./app-sidebar";
import ThemeSettings from "./theme-settings";
import { WorkspaceThemeProvider, useWorkspaceTheme } from "../../../providers/workspace-theme";
import "./styles/workspace-glass.css";
import "./styles/workspace-desktop.css";
import "./styles/workspace-family.css";
import type { PublicUser } from "@/features/auth/types";
import { Button } from "@/components/ui/button";

export default function WorkspaceShell({ children, user }: { children: ReactNode; user?: PublicUser }) {
  return (
    <WorkspaceThemeProvider>
      <WorkspaceContent user={user}>{children}</WorkspaceContent>
    </WorkspaceThemeProvider>
  );
}

function Brand() {
  return (
    <Link href="/home" className="dw-brand">
      <span className="dw-brand-mark">
        <Flower2 className="size-5.25" strokeWidth={1.65} aria-hidden="true" />
      </span>
      <span className="dw-label">
        <strong>有谱</strong>
        <small>DayWeave</small>
      </span>
    </Link>
  );
}

function WorkspaceContent({ children, user }: { children: ReactNode; user?: PublicUser }) {
  const [expanded, setExpanded] = useState(true);
  const { theme } = useWorkspaceTheme();

  return (
    <div data-theme={theme} className={`
      dw-workspace dw-desktop dw-family
      ${expanded ? "" : " dw-rail-collapsed"}
      transition-all ease-in-out duration-300
      `}>
      <aside className="dw-rail" aria-label="侧边栏">
        <Brand />
        <AppSidebar />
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
      <div className="dw-mobile-bar">
        <Brand />
        <div className="flex items-center gap-2"><ThemeSettings /><LogoutButton /></div>
      </div>
      <main id="workspace-main" className="dw-content">
        {children}
      </main>
      <div className="dw-mobile-nav">
        <AppSidebar />
      </div>
    </div>
  );
}
