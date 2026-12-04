import { expect, it } from "vitest";
import type { TaskListItem } from "@/features/tasks/types";
import { tasksDueByEndOfDay } from "@/app/(workspace)/home/_components/due-tasks-utils";

it("只提示未完成且截止时间不晚于今天的任务，并按截止时间排序", () => {
  const now = new Date(2026, 11, 4, 12).getTime();
  const task = (id: string, status: TaskListItem["status"], deadline: Date | null) =>
    ({ id, status, deadline_at: deadline?.toISOString() ?? null }) as TaskListItem;
  const tasks = [
    task("今日", "pending", new Date(2026, 11, 4, 23, 59)),
    task("明日", "pending", new Date(2026, 11, 5, 0)),
    task("已完成", "completed", new Date(2026, 11, 4, 9)),
    task("未设置", "pending", null),
    task("逾期", "in_progress", new Date(2026, 11, 3, 9)),
  ];
  expect(tasksDueByEndOfDay(tasks, now).map((item) => item.id)).toEqual(["逾期", "今日"]);
});
