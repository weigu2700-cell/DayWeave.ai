"use client";

import { useCallback, useContext, useState } from "react";
import Link from "next/link";
import { CalendarDays, ChevronRight, ListChecks, ListClock } from "lucide-react";
import WorkspaceAgenda from "../../_components/workspace-agenda";
import { WorkspaceDateContext } from "../../_components/workspace-date";
import DueTasks from "./due-tasks";

const dateLabel = new Intl.DateTimeFormat("zh-CN", { month: "long", day: "numeric" });
const weekday = new Intl.DateTimeFormat("zh-CN", { weekday: "long" });

export default function TodayView() {
  const [pane, setPane] = useState<"timeline" | "tasks">("timeline");
  const [day, setDay] = useState("");
  const setSelectedDate = useContext(WorkspaceDateContext);
  const selectDay = useCallback(
    (value: string) => {
      setDay(value);
      setSelectedDate?.(value);
    },
    [setSelectedDate],
  );
  const date = day ? new Date(day + "T00:00:00") : null;
  return (
    <article className="dw-page dw-page-home">
      <header className="planner-day-heading">
        <div>
          <time dateTime={day || undefined}>{date ? `${dateLabel.format(date)} · ${weekday.format(date)}` : " "}</time>
          <h1>我的一天</h1>
        </div>
        <Link href="/calendar">
          <CalendarDays size={16} aria-hidden="true" />
          打开日历
          <ChevronRight size={15} aria-hidden="true" />
        </Link>
      </header>
      <div className="dw-home-grid" data-pane={pane}>
        <div className="planner-pane-switch" role="group" aria-label="工作台视图">
          <button type="button" aria-pressed={pane === "timeline"} onClick={() => setPane("timeline")}>
            <ListClock size={16} aria-hidden="true" />
            时间线
          </button>
          <button type="button" aria-pressed={pane === "tasks"} onClick={() => setPane("tasks")}>
            <ListChecks size={16} aria-hidden="true" />
            任务清单
          </button>
        </div>
        <WorkspaceAgenda onDateChange={selectDay} home />
        <DueTasks />
      </div>
    </article>
  );
}
