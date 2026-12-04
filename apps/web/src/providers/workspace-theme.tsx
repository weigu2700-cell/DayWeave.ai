"use client";

import { ThemeProvider, useTheme } from "next-themes";
import { useSyncExternalStore, type ReactNode } from "react";

export const workspaceThemes = [
  { id: "light", name: "浅色", description: "明亮的白色界面", primary: "#171717", background: "#ffffff", secondary: "#e5e5e5" },
  { id: "dark", name: "深色", description: "柔和的黑色界面", primary: "#f5f5f5", background: "#171717", secondary: "#404040" },
] as const;

export type WorkspaceTheme = (typeof workspaceThemes)[number]["id"];

const subscribeToMount = () => () => {};
const getClientSnapshot = () => true;
const getServerSnapshot = () => false;

export function WorkspaceThemeProvider({ children }: { children: ReactNode }) {
  return <ThemeProvider attribute="class" storageKey="dayweave.color-scheme" defaultTheme="system" enableSystem>{children}</ThemeProvider>;
}

export function useWorkspaceTheme() {
  const { resolvedTheme, setTheme } = useTheme();
  const mounted = useSyncExternalStore(subscribeToMount, getClientSnapshot, getServerSnapshot);
  return { theme: (mounted && resolvedTheme === "dark" ? "dark" : "light") as WorkspaceTheme, setTheme };
}
