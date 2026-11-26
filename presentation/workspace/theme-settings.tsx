"use client";

import { Settings2 } from "lucide-react";
import { Button } from "@/presentation/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/presentation/components/ui/dialog";
import { useWorkspaceTheme, workspaceThemes } from "./workspace-theme";

export default function ThemeSettings() {
  const { theme, setTheme } = useWorkspaceTheme();

  return (
    <Dialog>
      <DialogTrigger
        render={
          <Button variant="ghost" className="dw-touch h-9 justify-start gap-2.5 rounded-[9px] px-3 text-[13px]" />
        }
      >
        <Settings2 className="size-4" aria-hidden="true" />
        <span className="dw-label">外观</span>
      </DialogTrigger>
      <DialogContent
        data-theme={theme}
        className="dw-glass-dialog dw-desktop-modal dw-theme-dialog w-[calc(100vw-2rem)] rounded-[32px]"
      >
        <DialogHeader className="pr-8 text-left">
          <DialogTitle className="text-xl font-semibold text-zinc-900">主题外观</DialogTitle>
          <DialogDescription className="leading-6">设置主要操作按钮的强调色。</DialogDescription>
        </DialogHeader>
        <fieldset className="space-y-2.5">
          <legend className="sr-only">选择主题</legend>
          {workspaceThemes.map((option) => (
            <label
              key={option.id}
              className="dw-theme-option dw-glass-inset flex cursor-pointer items-center gap-3 rounded-3xl px-4 py-2.5"
              data-selected={theme === option.id}
            >
              <input
                type="radio"
                name="workspace-theme"
                value={option.id}
                checked={theme === option.id}
                onChange={() => setTheme(option.id)}
                className="size-4 shrink-0 accent-[var(--dw-primary)]"
              />
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-medium text-zinc-800">{option.name}</span>
                <span className="mt-0.5 block text-xs leading-5 text-zinc-500">{option.description}</span>
              </span>
              <span className="flex shrink-0 -space-x-1" aria-hidden="true">
                {[option.background, option.secondary, option.primary].map((color) => (
                  <span
                    key={color}
                    className="size-4 rounded-full border border-white/80"
                    style={{ backgroundColor: color }}
                  />
                ))}
              </span>
            </label>
          ))}
        </fieldset>
      </DialogContent>
    </Dialog>
  );
}
