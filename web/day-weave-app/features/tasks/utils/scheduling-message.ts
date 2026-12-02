import type { TaskCreateAndScheduleResponse } from "../types";

export function schedulingMessage(scheduling: TaskCreateAndScheduleResponse["scheduling"]): string {
  switch (scheduling.state) {
    case "not_attempted":
      return scheduling.reason === "no_planning_window" ? "尚未提供可用时段，可手动安排。" : "尚未尝试自动排程。";
    case "failed":
      return "自动排程失败，可检查任务和日历后手动安排。";
    case "unknown":
      return "暂时无法确认排程结果，请先核对日历。";
    case "succeeded":
      if (scheduling.coverage === "needs_confirmation") return "已有安排的执行结果待确认，请先核对日历。";
      if (scheduling.unallocated_minutes === 0) return "任务已安排。";
      if (scheduling.unallocated_minutes !== null) {
        return scheduling.allocated_minutes
          ? `已安排 ${scheduling.allocated_minutes} 分钟，剩余 ${scheduling.unallocated_minutes} 分钟。`
          : `未找到合适的时段，剩余 ${scheduling.unallocated_minutes} 分钟。`;
      }
      return "排程已处理，请核对日历。";
  }
}
