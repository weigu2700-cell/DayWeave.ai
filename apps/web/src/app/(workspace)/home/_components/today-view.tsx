"use client";

import { useContext, useEffect, useState } from "react";
import WorkspaceAgenda from "../../_components/workspace-agenda";
import { WorkspaceDateContext } from "../../_components/workspace-date";
import DueTasks from "./due-tasks";
import Link from "next/link";
import { ArrowRight } from "lucide-react";

const dateLabel = new Intl.DateTimeFormat("zh-CN", { month: "long", day: "numeric", weekday: "long" });

export default function TodayView() {
  const [today, setToday] = useState("");
  const setSelectedDate = useContext(WorkspaceDateContext);
  useEffect(() => {
    const timer = setTimeout(() => setToday(dateLabel.format(new Date())), 0);
    return () => clearTimeout(timer);
  }, []);
  return (
    <article className="dw-page dw-page-home">
      <header className="dw-page-header dw-today-header max-[390px]:flex-wrap">
        <div>
          <p className="dw-date-label">{today || " "}</p>
          <h1>我的一天</h1>
          <p>先看清今天，再从眼前的一件事开始。</p>
        </div>
        <Link href="/calendar" className="dw-today-calendar-link">查看日历 <ArrowRight size={16} aria-hidden="true" /></Link>
      </header>
      <div className="dw-home-grid">
        <WorkspaceAgenda onDateChange={setSelectedDate} home />
        <DueTasks />
      </div>
    </article>
  );
}
