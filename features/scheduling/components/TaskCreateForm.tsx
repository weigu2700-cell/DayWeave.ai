"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";

import { ApiError } from "../../api/request";
import {createTask} from "../api/scheduling-api"
import type { TaskResponse } from "../types";
import TaskPriorityBadge from "./TaskPriorityBadge";

interface TaskCreateFormProps {
  onSuccess: (task: TaskResponse) => void;
  onCancel?: () => void;
}

const fieldClass = `
  dw-glass-field h-11 w-full min-w-0 rounded-full
  px-4 text-sm text-zinc-900 [&_select]:h-11 [&_select]:pl-4
`;

const labelClass = "block text-sm font-medium text-zinc-700";

export default function TaskCreateForm({
  onSuccess,
  onCancel,
}: TaskCreateFormProps) {
  const [title, setTitle] = useState("");
  const [minutes, setMinutes] = useState(60);
  const [priority, setPriority] = useState(2);
  const [earliestStart, setEarliestStart] = useState("");
  const [deadline, setDeadline] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submitTask() {
    if (submitting) return;

    if (!title.trim()) {
      setError("请输入任务名称");
      return;
    }

    if (!Number.isInteger(minutes) || minutes <= 0) {
      setError("预计时长必须为正整数");
      return;
    }

    if (
      earliestStart &&
      deadline &&
      new Date(earliestStart) >= new Date(deadline)
    ) {
      setError("截止时间必须晚于最早开始时间");
      return;
    }

    setSubmitting(true);
    setError(null);

    try {
      const task = await createTask({
        title: title.trim(),
        estimated_minutes: minutes,
        priority,
        allow_split: false,
        earliest_start_at: earliestStart
          ? new Date(earliestStart).toISOString()
          : null,
        deadline_at: deadline
          ? new Date(deadline).toISOString()
          : null,
      });

      onSuccess(task);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? `创建失败（HTTP ${err.status}）`
          : "网络异常，请稍后重试",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        void submitTask();
      }}
      className="flex flex-col"
      noValidate
    >
      {/* 表单主体 */}
      <div className="px-5 py-4 sm:px-7">
        <div className="grid gap-6 sm:grid-cols-2 sm:gap-8">
          {/* 左侧：基本信息 */}
          <section className="space-y-4">
            <div>
              <h3 className="text-sm font-semibold text-zinc-900">基本信息</h3>
              <p className="mt-0.5 text-xs text-zinc-500">任务内容与投入时间</p>
            </div>

            {/* 任务名称 */}
            <div className="space-y-1.5">
              <label htmlFor="task-title" className={labelClass}>
                任务名称 <span className="text-red-500">*</span>
              </label>
              <Input
                id="task-title"
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="例如：完成需求文档"
                autoComplete="off"
                maxLength={200}
                disabled={submitting}
                className={fieldClass}
              />
            </div>

            {/* 预计时长 */}
            <div className="space-y-1.5">
              <label htmlFor="task-minutes" className={labelClass}>
                预计时长 <span className="text-red-500">*</span>
              </label>
              <div className="relative">
                <Input
                  id="task-minutes"
                  type="number"
                  min={1}
                  step={1}
                  value={minutes}
                  onChange={(e) => setMinutes(Number(e.target.value))}
                  disabled={submitting}
                  className={`${fieldClass} pr-16`}
                />
                <span className="pointer-events-none absolute top-1/2 right-5 -translate-y-1/2 text-sm text-zinc-500">
                  分钟
                </span>
              </div>
            </div>

            {/* 优先级 */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between gap-2">
                <label htmlFor="task-priority" className={labelClass}>
                  优先级
                </label>
                <TaskPriorityBadge priority={priority} />
              </div>
              <NativeSelect
                id="task-priority"
                value={priority}
                onChange={(e) => setPriority(Number(e.target.value))}
                disabled={submitting}
                className={fieldClass}
              >
                <option value={1}>低优先级</option>
                <option value={2}>普通优先级</option>
                <option value={3}>高优先级</option>
              </NativeSelect>
            </div>
          </section>

          {/* 右侧：时间约束 */}
          <section className="dw-glass-divider space-y-4 sm:border-l sm:pl-8">
            <div>
              <h3 className="text-sm font-semibold text-zinc-900">时间约束</h3>
              <p className="mt-0.5 text-xs text-zinc-500">以下设置均为可选项</p>
            </div>

            {/* 最早开始 */}
            <div className="space-y-1.5">
              <label htmlFor="task-earliest" className={labelClass}>
                最早开始时间
              </label>
              <Input
                id="task-earliest"
                type="datetime-local"
                value={earliestStart}
                onChange={(e) => setEarliestStart(e.target.value)}
                disabled={submitting}
                className={fieldClass}
              />
            </div>

            {/* 截止时间 */}
            <div className="space-y-1.5">
              <label htmlFor="task-deadline" className={labelClass}>
                截止时间
              </label>
              <Input
                id="task-deadline"
                type="datetime-local"
                value={deadline}
                onChange={(e) => setDeadline(e.target.value)}
                disabled={submitting}
                className={fieldClass}
              />
            </div>

            {/* 自动排程说明 */}
            <div className="dw-glass-inset rounded-2xl px-3 py-2.5">
              <p className="text-sm font-medium text-zinc-700">关于自动排程</p>
              <p className="mt-1 text-xs leading-6 text-zinc-500">
                任务创建后，可以让有谱根据空闲时间和截止时间自动安排。
              </p>
            </div>
          </section>
        </div>

        {/* 错误提示 */}
        {error && (
          <div
            id="task-error"
            role="alert"
            className="dw-glass-error mt-4 rounded-lg px-3 py-2.5 text-xs text-red-700"
          >
            {error}
          </div>
        )}
      </div>

      {/* 底部操作区 */}
      <footer className="dw-glass-dialog-footer dw-glass-divider flex items-center justify-between gap-3 border-t px-5 py-3 sm:px-7">
        <p className="hidden text-sm text-zinc-500 sm:block">
          创建后可在任务列表中查看
        </p>
        <div className="ml-auto flex items-center gap-2">
          <Button
            type="button"
            onClick={onCancel}
            disabled={submitting}
            className="dw-glass-secondary h-10 rounded-full px-5 text-sm font-medium text-zinc-700"
          >
            取消
          </Button>
          <Button
            type="submit"
            disabled={submitting}
            className="dw-glass-primary h-10 min-w-28 rounded-full px-5 text-sm font-medium text-white"
          >
            {submitting ? "创建中…" : "创建任务"}
          </Button>
        </div>
      </footer>
    </form>
  );
}
