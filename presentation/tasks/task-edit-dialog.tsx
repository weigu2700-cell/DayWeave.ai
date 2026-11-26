"use client";

import { useDialogExit } from "@/presentation/hooks/use-dialog-exit";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { notifyBusinessChanged } from "@/presentation/hooks/planning-refresh";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/presentation/components/ui/dialog";
import { Button } from "@/presentation/components/ui/button";
import { useWorkspaceTheme } from "@/presentation/workspace/workspace-theme";
import { getRequestFailure } from "@/data-access/errors";
import { getTask } from "@/data-access/tasks/tasks-api";
import type { TaskResponse } from "@/data-access/tasks/types";
import TaskForm from "./task-form";

interface Props {
  taskId: string;
  onClose: () => void;
}

export default function TaskEditDialog({ taskId, onClose }: Props) {
  const { theme } = useWorkspaceTheme();
  const transition = useDialogExit(onClose);
  const [task, setTask] = useState<TaskResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const saving = useRef(false);
  const dirty = useRef(false);
  const confirmRef = useRef<HTMLDivElement>(null);
  const [confirmClose, setConfirmClose] = useState(false);

  useEffect(() => {
    let cancelled = false;
    void getTask(taskId)
      .then((value) => {
        if (!cancelled) setTask(value);
      })
      .catch((err) => {
        if (!cancelled)
          setError(
            getRequestFailure(err)?.status === 404
              ? "任务已不存在，请关闭弹窗并刷新列表。"
              : "加载任务详情失败，请重试。",
          );
      });
    return () => {
      cancelled = true;
    };
  }, [taskId, attempt]);

  useEffect(() => {
    if (confirmClose) confirmRef.current?.focus();
  }, [confirmClose]);

  function close() {
    if (saving.current) return;
    if (dirty.current) setConfirmClose(true);
    else transition.close();
  }

  return (
    <Dialog
      open={transition.open}
      onOpenChange={(open) => {
        if (!open) close();
      }}
      onOpenChangeComplete={transition.onOpenChangeComplete}
    >
      <DialogContent
        data-theme={theme}
        className="dw-glass-dialog dw-desktop-modal flex max-h-[calc(100dvh-2rem)] w-[calc(100vw-2rem)] max-w-3xl flex-col gap-0 overflow-hidden rounded-[28px] p-0 sm:max-w-3xl"
      >
        <DialogHeader className="dw-glass-dialog-header dw-glass-divider shrink-0 space-y-1 border-b px-5 py-5 pr-12 sm:px-7">
          <DialogTitle className="text-xl font-semibold tracking-tight text-zinc-900">
            {task && !["pending", "in_progress"].includes(task.status) ? "任务详情" : "编辑任务"}
          </DialogTitle>
          <DialogDescription className="text-sm leading-6 text-zinc-500">
            修改任务信息和时间安排要求。
          </DialogDescription>
        </DialogHeader>
        {task ? (
          <TaskForm
            key={task.id}
            initialTask={task}
            onCancel={close}
            onSavingChange={(value) => {
              saving.current = value;
            }}
            onDirtyChange={(value) => {
              dirty.current = value;
              setConfirmClose(false);
            }}
            onSuccess={(_, result) => {
              dirty.current = false;
              transition.close(() => {
                onClose();
                notifyBusinessChanged();
                toast.success(result?.schedule_invalidated ? "修改已保存，请重新安排任务" : "修改已保存");
              });
            }}
          />
        ) : error ? (
          <div className="space-y-4 px-7 py-8">
            <p role="alert" className="text-sm text-red-700">
              {error}
            </p>
            <Button
              variant="secondary"
              onClick={() => {
                setError(null);
                setAttempt((value) => value + 1);
              }}
            >
              重新加载
            </Button>
          </div>
        ) : (
          <p role="status" className="px-7 py-10 text-sm text-zinc-500">
            正在加载任务详情…
          </p>
        )}
        {confirmClose && (
          <div
            ref={confirmRef}
            tabIndex={-1}
            role="alert"
            className="dw-glass-divider shrink-0 space-y-3 focus:outline-2 focus:outline-offset-[-2px] border-t px-5 py-4 sm:px-7"
          >
            <p className="text-sm text-zinc-700">还有未保存的修改，确定放弃吗？</p>
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setConfirmClose(false)}>
                继续编辑
              </Button>
              <Button onClick={() => transition.close()}>放弃修改</Button>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
