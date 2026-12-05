"use client";

import { useCallback, useContext, useState } from "react";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import WorkspaceAgenda from "../../_components/workspace-agenda";
import { WorkspaceDateContext } from "../../_components/workspace-date";
import DueTasks from "./due-tasks";

const monthLabel = new Intl.DateTimeFormat("zh-CN", { year: "numeric", month: "long" });
const weekdayLabel = new Intl.DateTimeFormat("zh-CN", { weekday: "long" });

export default function TodayView() {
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
      <header className="dw-page-header dw-today-header">
        <div>
          <h1>我的一天</h1>
          <Link href="/calendar" className="dw-today-calendar-link">
            查看完整日历 <ArrowUpRight size={15} aria-hidden="true" />
          </Link>
        </div>
        <time className="dw-date-stamp" dateTime={day || undefined}>
          <span>
            {date && monthLabel.format(date)}
            <small>{date && weekdayLabel.format(date)}</small>
          </span>
          <strong>{day.slice(-2)}</strong>
        </time>
      </header>
      <div className="dw-home-grid">
        <WorkspaceAgenda onDateChange={selectDay} home />
        <DueTasks />
      </div>
    </article>
  );
}
