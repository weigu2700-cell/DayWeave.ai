"use client";

import { Settings2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { useWorkspaceTheme, workspaceThemes } from "../../../providers/workspace-theme";

export default function ThemeSettings() {
  const { theme, setTheme } = useWorkspaceTheme();

  return (
    <Dialog>
      <DialogTrigger
        render={
          <Button aria-label="外观" variant="ghost" className="dw-touch h-9 justify-start gap-2.5 rounded-[9px] px-3 text-[13px]" />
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
          <DialogTitle className="text-xl font-semibold text-foreground">主题外观</DialogTitle>
          <DialogDescription className="leading-6">选择浅色或深色外观。</DialogDescription>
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
                className="size-4 shrink-0 accent-(--dw-primary)"
              />
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-medium text-foreground">{option.name}</span>
                <span className="mt-0.5 block text-xs leading-5 text-muted-foreground">{option.description}</span>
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
