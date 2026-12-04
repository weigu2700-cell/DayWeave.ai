import { describe, expect, it } from "vitest";
import { schedulingMessage, taskFormChanges, taskFormValues } from "@/features/tasks/utils";

describe("任务表单", () => {
  it("仅提交修改的字段，并去除标题首尾空格", () => {
    const initial = taskFormValues();
    expect(taskFormChanges(initial, { ...initial, title: "  写计划  ", description: "说明" })).toEqual({
      title: "写计划",
      description: "说明",
    });
  });

  it("未更改的时间和只有空白变化的标题不会被覆盖", () => {
    const initial = { ...taskFormValues(), title: "任务", deadline_at: "2026-12-04T10:30" };
    expect(taskFormChanges(initial, { ...initial, title: " 任务 " })).toEqual({});
  });

  it("清空已有描述时提交 null", () => {
    const initial = { ...taskFormValues(), description: "旧内容" };
    expect(taskFormChanges(initial, { ...initial, description: "" })).toEqual({ description: null });
  });
});

describe("排程反馈", () => {
  const base = { block_ids: [], allocated_minutes: 0, unallocated_minutes: null, coverage: null, reason: null };

  it("区分未知结果和已确认的部分排程", () => {
    expect(schedulingMessage({ ...base, state: "unknown" })).toContain("无法确认");
    expect(schedulingMessage({ ...base, state: "succeeded", allocated_minutes: 30, unallocated_minutes: 45 }))
      .toBe("已安排 30 分钟，剩余 45 分钟。");
  });

  it("没有排程窗口时提示手动安排", () => {
    expect(schedulingMessage({ ...base, state: "not_attempted", reason: "no_planning_window" }))
      .toBe("尚未提供可用时段，可手动安排。");
  });
});
