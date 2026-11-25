"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import { Flower2 } from "lucide-react";
import AppSidebar from "./app-sidebar";
import ThemeSettings from "./theme-settings";
import { WorkspaceThemeProvider, useWorkspaceTheme } from "./workspace-theme";
import "./workspace-glass.css";
import "./workspace-desktop.css";
import "./workspace-family.css";

export default function WorkspaceShell({ children }: { children: ReactNode }) {
  return (
    <WorkspaceThemeProvider>
      <WorkspaceContent>{children}</WorkspaceContent>
    </WorkspaceThemeProvider>
  );
}

function Brand() {
  return (
    <Link href="/home" className="dw-brand">
      <span className="dw-brand-mark">
        <Flower2 className="size-[21px]" strokeWidth={1.65} aria-hidden="true" />
      </span>
      <span>
        <strong>有谱</strong>
        <small>DayWeave</small>
      </span>
    </Link>
  );
}

function WorkspaceContent({ children }: { children: ReactNode }) {
  const { theme } = useWorkspaceTheme();
  return (
    <div data-theme={theme} className="dw-workspace dw-desktop dw-family">
      <aside className="dw-rail" aria-label="侧边栏">
        <Brand />
        <AppSidebar />
        <div className="dw-rail-footer">
          <ThemeSettings />
        </div>
      </aside>
      <div className="dw-mobile-bar">
        <Brand />
        <ThemeSettings />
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
