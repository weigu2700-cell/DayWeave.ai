"use client";

import { createContext, useContext, useSyncExternalStore, type ReactNode } from "react";

export const workspaceThemes = [
  {
    id: "ocean",
    name: "晴空蓝",
    description: "白底与清亮的蓝色操作按钮",
    primary: "#2167a5",
    background: "#f7f9fb",
    secondary: "#684fb3",
  },
  {
    id: "garden",
    name: "庭院绿",
    description: "暖白底色与松绿色控件",
    primary: "#365d51",
    background: "#f6f5ee",
    secondary: "#c5876b",
  },
  {
    id: "graphite",
    name: "石墨白",
    description: "浅灰导航、白色内容和石墨色控件",
    primary: "#242529",
    background: "#f7f7f9",
    secondary: "#62666d",
  },
  {
    id: "sunrise",
    name: "晨光杏橙",
    description: "暖杏背景、陶橙主色与雾蓝点缀",
    primary: "#B65038",
    background: "#F5EEE6",
    secondary: "#3F6C8D",
  },
  {
    id: "tide",
    name: "海盐雾蓝",
    description: "冷白背景、雾蓝主色与浅杏点缀",
    primary: "#325E98",
    background: "#EDF2F7",
    secondary: "#B66B43",
  },
  {
    id: "berry",
    name: "暮色莓果",
    description: "柔粉背景、莓果主色与鼠尾草点缀",
    primary: "#93445E",
    background: "#F5EDEF",
    secondary: "#53716B",
  },
] as const;

export type WorkspaceTheme = (typeof workspaceThemes)[number]["id"];

const defaultTheme: WorkspaceTheme = "ocean";
const storageKey = "dayweave.workspace-theme";
const listeners = new Set<() => void>();
let currentTheme: WorkspaceTheme | undefined;

function readStoredTheme(): WorkspaceTheme {
  try {
    const stored = localStorage.getItem(storageKey);
    return workspaceThemes.find((theme) => theme.id === stored)?.id ?? defaultTheme;
  } catch {
    return defaultTheme;
  }
}

function getSnapshot() {
  currentTheme ??= readStoredTheme();
  return currentTheme;
}

function getServerSnapshot() {
  return defaultTheme;
}

function notify() {
  listeners.forEach((listener) => listener());
}

function setTheme(theme: WorkspaceTheme) {
  currentTheme = theme;
  try {
    localStorage.setItem(storageKey, theme);
  } catch {
    // Storage may be unavailable; switching still works for this visit.
  }
  notify();
}

function subscribe(listener: () => void) {
  listeners.add(listener);

  function onStorage(event: StorageEvent) {
    if (event.key === storageKey || event.key === null) {
      currentTheme = readStoredTheme();
      notify();
    }
  }

  window.addEventListener("storage", onStorage);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", onStorage);
  };
}

const ThemeContext = createContext<{
  theme: WorkspaceTheme;
  setTheme: (theme: WorkspaceTheme) => void;
} | null>(null);

export function WorkspaceThemeProvider({ children }: { children: ReactNode }) {
  const theme = useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);
  return <ThemeContext value={{ theme, setTheme }}>{children}</ThemeContext>;
}

export function useWorkspaceTheme() {
  const context = useContext(ThemeContext);
  if (!context) throw new Error("Workspace theme requires WorkspaceThemeProvider");
  return context;
}
