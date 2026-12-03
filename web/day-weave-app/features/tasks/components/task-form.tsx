"use client";

import { useId, useRef, useState } from "react";
import { Info } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";
import { getRequestFailure } from "@/lib/api/errors";
import { editTask } from "@/features/tasks/api/tasks-api";
import { creationFailureMessage } from "@/features/tasks/hooks/use-task-creation";
import type { TaskResponse, TaskConstraintsUpdateResponse, TaskCreateInput } from "@/features/tasks/types";
import { taskFormValues, taskFormChanges, taskFormPayload, type TaskFormValues } from "../utils";
import TaskPriorityBadge from "./task-priority-badge";

type TaskFormProps = {
  onCancel?: () => void;
  onSavingChange?: (saving: boolean) => void;
  onDirtyChange?: (dirty: boolean) => void;
} & (
  | {
      initialTask: TaskResponse;
      onSuccess: (task: TaskResponse, result: TaskConstraintsUpdateResponse) => void;
      onCreate?: never;
    }
  | {
      initialTask?: undefined;
      onSuccess?: never;
      onCreate: (input: TaskCreateInput) => Promise<void>;
    }
);

const fieldClass = "h-11 w-full min-w-0 rounded-full px-4 text-sm text-foreground [&_select]:h-11 [&_select]:pl-4";
const labelClass = "block text-sm font-medium text-foreground";

function editFailureMessage(cause: unknown): string {
  const error = getRequestFailure(cause);
  if (!error) return "网络异常，无法确认是否保存，请检查网络后重新打开任务核对。";
  if (error.status === 404) return "任务已不存在，请关闭弹窗并刷新列表。";
  if (typeof error.detail === "string") return error.detail;
  if (Array.isArray(error.detail)) {
    return error.detail.map((item: { msg?: string }) => item.msg ?? "字段格式不正确").join("；");
  }
  return `保存失败（HTTP ${error.status}），请检查后重试。`;
}

export function TaskForm({ initialTask, onSuccess, onCreate, onCancel, onSavingChange, onDirtyChange }: TaskFormProps) {
  const id = useId();
  const [initial] = useState(() => taskFormValues(initialTask));
  const [values, setValues] = useState(initial);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const errorRef = useRef<HTMLDivElement>(null);
  const pending = useRef(false);
  const editing = !!initialTask;
  const readOnly = editing && !["pending", "in_progress"].includes(initialTask.status);
  const changes = taskFormChanges(initial, values);
  const dirty = Object.keys(changes).length > 0;
  const constraintsChanged = [
    "estimated_minutes",
    "earliest_start_at",
    "preferred_end_at",
    "deadline_at",
    "allow_split",
  ].some((key) => key in changes);

  function update<K extends keyof TaskFormValues>(key: K, value: TaskFormValues[K]) {
    const next = { ...values, [key]: value };
    setValues(next);
    onDirtyChange?.(Object.keys(taskFormChanges(initial, next)).length > 0);
    setError(null);
  }

  function fail(message: string) {
    setError(message);
    requestAnimationFrame(() => errorRef.current?.focus());
  }

  async function submitTask() {
    if (pending.current || readOnly || (editing && !dirty)) return;
    if (!values.title.trim()) return fail("请输入任务名称。");
    if (!Number.isInteger(values.estimated_minutes) || values.estimated_minutes <= 0)
      return fail("预计时长必须为正整数。");
    const { earliest_start_at: earliest, preferred_end_at: preferred, deadline_at: deadline } = values;
    if (earliest && deadline && new Date(earliest) >= new Date(deadline)) return fail("截止时间必须晚于最早开始时间。");
    if (earliest && preferred && new Date(earliest) >= new Date(preferred))
      return fail("偏好结束时间必须晚于最早开始时间。");
    if (preferred && deadline && new Date(preferred) > new Date(deadline))
      return fail("偏好结束时间不得晚于截止时间。");
    pending.current = true;
    setSubmitting(true);
    onSavingChange?.(true);
    setError(null);
    try {
      if (initialTask) {
        const result = await editTask(initialTask.id, changes);
        onSuccess(result.task, result);
      } else {
        await onCreate(taskFormPayload(values) as TaskCreateInput);
      }
    } catch (err) {
      fail(editing ? editFailureMessage(err) : creationFailureMessage(err));
    } finally {
      pending.current = false;
      setSubmitting(false);
      onSavingChange?.(false);
    }
  }

  const dateField = (key: "earliest_start_at" | "preferred_end_at" | "deadline_at", label: string) => (
    <div className="space-y-1.5">
      <label htmlFor={`${id}-${key}`} className={labelClass}>
        {label}
      </label>
      <Input
        id={`${id}-${key}`}
        type="datetime-local"
        value={values[key]}
        onChange={(e) => update(key, e.target.value)}
        className={fieldClass}
      />
    </div>
  );

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void submitTask();
      }}
      className="flex min-h-0 flex-1 flex-col overflow-hidden"
      noValidate
      aria-busy={submitting}
      aria-describedby={error ? `${id}-error` : undefined}
    >
      <div className="min-h-0 overflow-y-auto overscroll-contain px-5 py-5 sm:px-7">
        {readOnly && (
          <p className="dw-glass-inset mb-5 rounded-2xl px-4 py-3 text-sm text-muted-foreground">
            该任务已完成或取消，仅可查看任务信息。
          </p>
        )}
        <fieldset disabled={submitting || readOnly} className="grid min-w-0 gap-6 sm:grid-cols-2 sm:gap-8">
          <section className="min-w-0 space-y-4" aria-label="基本信息">
            <div>
              <h3 className="text-sm font-semibold text-foreground">基本信息</h3>
              <p className="mt-1 text-xs text-muted-foreground">任务内容与投入时间</p>
            </div>
            <div className="space-y-1.5">
              <label htmlFor={`${id}-title`} className={labelClass}>
                任务名称 <span aria-hidden="true">*</span>
              </label>
              <Input
                id={`${id}-title`}
                value={values.title}
                onChange={(e) => update("title", e.target.value)}
                placeholder="例如：完成需求文档"
                autoComplete="off"
                maxLength={200}
                required
                className={fieldClass}
              />
            </div>
            <div className="space-y-1.5">
              <label htmlFor={`${id}-description`} className={labelClass}>
                任务描述
              </label>
              <textarea
                id={`${id}-description`}
                value={values.description}
                onChange={(e) => update("description", e.target.value)}
                placeholder="补充任务内容与完成要求"
                maxLength={500}
                rows={3}
                className="dw-glass-inset min-h-24 w-full resize-y rounded-2xl border px-4 py-3 text-sm text-foreground placeholder:text-muted-foreground focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-50"
              />
            </div>
            <div className="space-y-1.5">
              <label htmlFor={`${id}-minutes`} className={labelClass}>
                预计时长 <span aria-hidden="true">*</span>
              </label>
              <div className="relative">
                <Input
                  id={`${id}-minutes`}
                  type="number"
                  min={1}
                  step={1}
                  value={Number.isNaN(values.estimated_minutes) ? "" : values.estimated_minutes}
                  onChange={(e) => update("estimated_minutes", e.target.value === "" ? NaN : Number(e.target.value))}
                  required
                  className={`${fieldClass} pr-16`}
                />
                <span className="pointer-events-none absolute top-1/2 right-5 -translate-y-1/2 text-sm text-muted-foreground">
                  分钟
                </span>
              </div>
            </div>
            <div className="space-y-1.5">
              <div className="flex items-center justify-between gap-2">
                <label htmlFor={`${id}-priority`} className={labelClass}>
                  优先级
                </label>
                <TaskPriorityBadge priority={values.priority} />
              </div>
              <NativeSelect
                id={`${id}-priority`}
                value={values.priority}
                onChange={(e) => update("priority", Number(e.target.value) as 1 | 2 | 3)}
                className={fieldClass}
              >
                <option value={1}>低优先级</option>
                <option value={2}>普通优先级</option>
                <option value={3}>高优先级</option>
              </NativeSelect>
            </div>
          </section>
          <section className="dw-glass-divider min-w-0 space-y-4 sm:border-l sm:pl-8" aria-label="时间安排">
            <div>
              <h3 className="text-sm font-semibold text-foreground">时间安排</h3>
              <p className="mt-1 text-xs text-muted-foreground">按当前设备时区显示，留空表示不限制</p>
            </div>
            {dateField("earliest_start_at", "最早开始时间")}
            {dateField("deadline_at", "截止时间")}
            {dateField("preferred_end_at", "偏好结束时间")}
            <label className="dw-glass-inset flex min-h-16 cursor-pointer items-center gap-3 rounded-2xl px-4 py-3">
              <input
                type="checkbox"
                checked={values.allow_split}
                onChange={(e) => update("allow_split", e.target.checked)}
                className="size-4 shrink-0 accent-zinc-900"
              />
              <span>
                <span className="block text-sm font-medium text-foreground">允许拆分任务</span>
                <span className="mt-1 block text-xs text-muted-foreground">允许分时段完成</span>
              </span>
            </label>
            <div className="dw-glass-inset flex gap-2.5 rounded-2xl px-3 py-3" role="note">
              <Info className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
              <div>
                <p className="text-sm font-medium text-foreground">{editing ? "排程提醒" : "关于自动排程"}</p>
                <p className="mt-1 text-xs leading-6 text-muted-foreground">
                  {editing
                    ? "修改时间约束可能导致原有排程失效，需要重新安排任务。"
                    : "任务创建后，可根据空闲时间安排。"}
                </p>
              </div>
            </div>
          </section>
        </fieldset>
        {error && (
          <div
            ref={errorRef}
            id={`${id}-error`}
            tabIndex={-1}
            role="alert"
            className="dw-glass-error mt-5 rounded-2xl px-4 py-3 text-sm text-destructive focus:outline-2 focus:outline-offset-2"
          >
            {error}
          </div>
        )}
      </div>
      <footer
        style={{ background: "var(--dw-surface, white)" }}
        className="dw-glass-dialog-footer dw-glass-divider shrink-0 flex items-center justify-between gap-3 border-t px-5 py-4 sm:px-7"
      >
        <p className="hidden text-xs text-muted-foreground sm:block" aria-live="polite">
          {editing
            ? readOnly
              ? "任务详情"
              : !dirty
                ? "尚未修改"
                : constraintsChanged
                  ? "时间安排有变更"
                  : "基本信息有变更"
            : "创建后可在任务列表中查看"}
        </p>
        <div className="ml-auto flex items-center gap-2">
          <Button
            type="button"
            onClick={onCancel}
            variant="secondary"
            disabled={submitting}
            className="h-11 rounded-full px-5 text-sm text-foreground"
          >
            {readOnly ? "关闭" : "取消"}
          </Button>
          {!readOnly && (
            <Button
              type="submit"
              disabled={submitting || (editing && !dirty)}
              className="h-11 min-w-28 rounded-full px-5 text-sm text-primary-foreground"
            >
              {submitting ? (editing ? "保存中…" : "创建中…") : editing ? "保存修改" : "创建任务"}
            </Button>
          )}
        </div>
      </footer>
    </form>
  );
}
