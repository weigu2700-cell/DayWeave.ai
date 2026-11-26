"use client";

import { useDialogExit } from "@/presentation/hooks/use-dialog-exit";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/presentation/components/ui/button";
import { Input } from "@/presentation/components/ui/input";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/presentation/components/ui/dialog";
import { useWorkspaceTheme } from "@/presentation/workspace/workspace-theme";
import DataState from "@/presentation/components/ui/data-state";
import { toast } from "sonner";
import { createEvent, deleteEvent, getEvent, updateEvent } from "@/data-access/planning/calendar-events-api";
import { cancelBlock, getBlock, moveBlock } from "@/data-access/planning/time-blocks-api";
import { requestErrorMessage } from "@/presentation/shared/request-error-message";
import { notifyBusinessChanged } from "@/presentation/hooks/planning-refresh";
import { toLocalDateTime } from "@/presentation/shared/date";

type Props = {
  kind: "calendar-events" | "task-blocks";
  id?: string;
  day?: string;
  title?: string;
  onClose: () => void;
};
type Detail = { title: string; description: string; start: string; end: string; status?: string };

function AgendaItemForm({
  kind,
  id,
  initial,
  onClose,
  onSavingChange,
}: Pick<Props, "kind" | "id" | "onClose"> & { initial: Detail; onSavingChange: (saving: boolean) => void }) {
  const block = kind === "task-blocks";
  const [locked] = useState(() => block && (initial.status !== "scheduled" || Date.parse(initial.start) <= Date.now()));
  const [title, setTitle] = useState(initial.title);
  const [description, setDescription] = useState(initial.description);
  const initialStart = toLocalDateTime(initial.start);
  const initialEnd = toLocalDateTime(initial.end);
  const [start, setStart] = useState(initialStart);
  const [end, setEnd] = useState(initialEnd);
  const dirty =
    !id ||
    title.trim() !== initial.title ||
    description !== initial.description ||
    start !== initialStart ||
    (!block && end !== initialEnd);
  const [confirm, setConfirm] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef(false);

  async function save(remove = false) {
    if (pending.current || locked || (!dirty && !remove)) return;
    setError("");
    pending.current = true;
    onSavingChange(true);
    setSaving(true);
    try {
      if (remove && id) {
        await (block ? cancelBlock(id) : deleteEvent(id));
      } else if (block && id) {
        const newStart = new Date(start);
        const duration = Date.parse(initial.end) - Date.parse(initial.start);
        await moveBlock(id, {
          start_at: newStart.toISOString(),
          end_at: new Date(newStart.getTime() + duration).toISOString(),
        });
      } else {
        const startAt = id && start === initialStart ? initial.start : new Date(start).toISOString();
        const endAt = id && end === initialEnd ? initial.end : new Date(end).toISOString();
        if (!title.trim() || Date.parse(endAt) <= Date.parse(startAt)) {
          setError("请填写事件名称，并确保结束时间晚于开始时间。");
          return;
        }
        if (id) {
          await updateEvent(id, {
            ...(title.trim() !== initial.title && { title: title.trim() }),
            ...(description !== initial.description && { description: description || null }),
            ...(start !== initialStart && { start_at: startAt }),
            ...(end !== initialEnd && { end_at: endAt }),
          });
        } else {
          await createEvent({
            title: title.trim(),
            description: description || null,
            start_at: startAt,
            end_at: endAt,
          });
        }
      }
      notifyBusinessChanged();
      toast.success(
        remove ? (block ? "排程已取消，任务回到待安排" : "事件已删除") : block ? "排程已调整" : "事件已保存",
      );
      onClose();
    } catch (err) {
      setError(requestErrorMessage(err));
    } finally {
      pending.current = false;
      onSavingChange(false);
      setSaving(false);
    }
  }

  return (
    <form
      className="space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        void save();
      }}
    >
      {locked && <p className="dw-glass-inset rounded-xl p-3 text-sm">该时间块已开始、完成或取消，保留原有记录。</p>}
      <fieldset disabled={saving || locked} className="space-y-3">
        {!block && (
          <>
            <label className="grid gap-1.5">
              事件名称
              <Input required maxLength={200} value={title} onChange={(event) => setTitle(event.target.value)} />
            </label>
            <label className="grid gap-1.5">
              描述
              <textarea
                maxLength={500}
                rows={2}
                className="dw-glass-field rounded-xl px-3 py-2"
                value={description}
                onChange={(event) => setDescription(event.target.value)}
              />
            </label>
          </>
        )}
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="grid gap-1.5">
            开始时间
            <Input type="datetime-local" required value={start} onChange={(event) => setStart(event.target.value)} />
          </label>
          <label className="grid gap-1.5">
            结束时间
            <Input
              type="datetime-local"
              required
              value={
                block && start !== initialStart && start
                  ? toLocalDateTime(new Date(Date.parse(start) + Date.parse(initial.end) - Date.parse(initial.start)))
                  : end
              }
              disabled={block}
              onChange={(event) => setEnd(event.target.value)}
            />
          </label>
        </div>
      </fieldset>
      {block && !locked && <p className="text-xs text-zinc-600">调整开始时间时保留原排程时长。</p>}
      {error && (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      )}
      {confirm && (
        <p role="alert" className="text-sm">
          {block ? "取消后任务将回到待安排。" : "确认删除该日历事件？"}
        </p>
      )}
      <div className="flex flex-wrap justify-end gap-2">
        {id && !locked && (
          <Button
            className="mr-auto"
            type="button"
            variant="ghost"
            disabled={saving}
            onClick={() => setConfirm(!confirm)}
          >
            {confirm ? "返回" : block ? "取消排程" : "删除事件"}
          </Button>
        )}
        {confirm ? (
          <Button type="button" variant="destructive" disabled={saving} onClick={() => void save(true)}>
            {block ? "确认取消排程" : "确认删除"}
          </Button>
        ) : (
          <>
            <Button type="button" variant="secondary" disabled={saving} onClick={onClose}>
              关闭
            </Button>
            {!locked && (
              <Button type="submit" disabled={saving || !dirty}>
                {saving ? "保存中…" : "保存"}
              </Button>
            )}
          </>
        )}
      </div>
    </form>
  );
}

export default function AgendaItemDialog({ kind, id, day, title, onClose }: Props) {
  const { theme } = useWorkspaceTheme();
  const transition = useDialogExit(onClose);
  const saving = useRef(false);
  const [details, setDetails] = useState<{ data?: Detail; error?: string }>();
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    if (!id) return;
    let active = true;
    const request =
      kind === "task-blocks"
        ? getBlock(id).then((block): Detail => ({
            title: title ?? "任务时间块",
            description: "",
            start: block.start_at,
            end: block.end_at,
            status: block.status,
          }))
        : getEvent(id).then((event): Detail => ({
            title: event.title,
            description: event.description ?? "",
            start: event.start_at,
            end: event.end_at,
          }));
    void request
      .then((data) => {
        if (active) setDetails({ data });
      })
      .catch((err) => {
        if (active) setDetails({ error: requestErrorMessage(err) });
      });
    return () => {
      active = false;
    };
  }, [id, kind, retry, title]);

  const selected = day ?? toLocalDateTime(new Date()).slice(0, 10);
  const initial = id
    ? details?.data
    : { title: "", description: "", start: selected + "T09:00", end: selected + "T10:00" };
  return (
    <Dialog
      open={transition.open}
      disablePointerDismissal={!!initial}
      onOpenChange={(open) => {
        if (!open && !saving.current) transition.close();
      }}
      onOpenChangeComplete={transition.onOpenChangeComplete}
    >
      <DialogContent
        data-dialog-size="compact"
        data-theme={theme}
        showCloseButton={!initial}
        className="dw-glass-dialog dw-desktop-modal sm:max-w-xl p-6"
      >
        <DialogHeader>
          <DialogTitle>{kind === "task-blocks" ? "排程详情" : id ? "日历事件" : "新建日历事件"}</DialogTitle>
          <DialogDescription>
            {kind === "task-blocks" ? (title ?? "查看和调整任务时间块。") : "设置此事件在日历上占用的时间。"}
          </DialogDescription>
        </DialogHeader>
        {initial ? (
          <AgendaItemForm
            kind={kind}
            id={id}
            initial={initial}
            onClose={() => transition.close()}
            onSavingChange={(value) => {
              saving.current = value;
            }}
          />
        ) : (
          <DataState
            loading={!details}
            error={details?.error}
            onRetry={() => {
              setDetails(undefined);
              setRetry((value) => value + 1);
            }}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}
