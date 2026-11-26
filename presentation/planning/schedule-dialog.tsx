"use client";

import { useDialogExit } from "@/presentation/hooks/use-dialog-exit";
import { useRef, useState } from "react";
import { Button } from "@/presentation/components/ui/button";
import { Input } from "@/presentation/components/ui/input";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/presentation/components/ui/dialog";
import { useWorkspaceTheme } from "@/presentation/workspace/workspace-theme";
import { requestErrorMessage } from "@/presentation/shared/request-error-message";
import { scheduleTask } from "@/data-access/planning/time-blocks-api";
import type { TaskTimeBlockResponse } from "@/data-access/planning/types";
import { toDateKey } from "@/presentation/shared/date";

export default function ScheduleDialog({
  task,
  initialDate,
  onClose,
  onScheduled,
}: {
  task: { id: string; title: string; estimated_minutes: number; earliest_start_at: string | null };
  initialDate?: string;
  onClose: () => void;
  onScheduled: (block: TaskTimeBlockResponse) => void;
}) {
  const { theme } = useWorkspaceTheme();
  const transition = useDialogExit(onClose);
  const today = toDateKey(new Date());
  const earliest = task.earliest_start_at ? toDateKey(new Date(task.earliest_start_at)) : today;
  const [day, setDay] = useState(() => [today, earliest, initialDate ?? today].sort().at(-1) ?? today);
  const [from, setFrom] = useState("09:00");
  const [until, setUntil] = useState("18:00");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef(false);

  async function submit() {
    if (pending.current) return;
    const dayStart = new Date(day + "T" + from);
    const end = new Date(day + "T" + until);
    // Round forward so the displayed minute never starts in the past.
    const start = new Date(Math.max(dayStart.getTime(), Math.ceil(Date.now() / 60000) * 60000));
    if (!(end > start)) {
      setError("请选择未来且结束时间晚于开始时间的窗口。");
      return;
    }
    pending.current = true;
    setSaving(true);
    setError("");
    try {
      const block = await scheduleTask(task.id, { window_start: start.toISOString(), window_end: end.toISOString() });
      transition.close(() => onScheduled(block));
    } catch (err) {
      setError(requestErrorMessage(err));
    } finally {
      pending.current = false;
      setSaving(false);
    }
  }

  return (
    <Dialog
      open={transition.open}
      onOpenChange={(open) => {
        if (!open && !pending.current) transition.close();
      }}
      onOpenChangeComplete={transition.onOpenChangeComplete}
    >
      <DialogContent
        data-dialog-size="compact"
        data-theme={theme}
        className="dw-glass-dialog dw-desktop-modal sm:max-w-lg p-6"
      >
        <DialogHeader>
          <DialogTitle>安排任务</DialogTitle>
          <DialogDescription>
            {task.title} · {task.estimated_minutes} 分钟。系统会在所选窗口内找最早可用时段。
          </DialogDescription>
        </DialogHeader>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void submit();
          }}
          className="space-y-4"
        >
          <fieldset disabled={saving} className="grid gap-3">
            <label className="grid gap-1.5">
              安排日期
              <Input type="date" min={today} required value={day} onChange={(event) => setDay(event.target.value)} />
            </label>
            <div className="grid grid-cols-2 gap-3">
              <label className="grid gap-1.5">
                窗口开始
                <Input type="time" required value={from} onChange={(event) => setFrom(event.target.value)} />
              </label>
              <label className="grid gap-1.5">
                窗口结束
                <Input type="time" required value={until} onChange={(event) => setUntil(event.target.value)} />
              </label>
            </div>
          </fieldset>
          {error && (
            <p className="text-sm text-red-700" role="alert">
              {error}
            </p>
          )}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" disabled={saving} onClick={() => transition.close()}>
              取消
            </Button>
            <Button type="submit" disabled={saving}>
              {saving ? "安排中…" : "确认安排"}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
