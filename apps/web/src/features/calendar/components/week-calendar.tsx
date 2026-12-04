"use client";

import type { ReactNode } from "react";
import { getWeekDays, toDateKey } from "@/lib/datetime";

interface WeekCalendarProps {
  selectedDate: string;
  onSelectDate: (date: string) => void;
  referenceDate: Date;
  todayKey: string;
  controls?: ReactNode;
  dayCounts?: ReadonlyMap<string, number>;
  compact?: boolean;
}

const weekdays = ["一", "二", "三", "四", "五", "六", "日"];
const dateRange = new Intl.DateTimeFormat("zh-CN", { month: "long", day: "numeric" });

export default function WeekCalendar({
  selectedDate,
  onSelectDate,
  referenceDate,
  todayKey,
  controls,
  dayCounts,
  compact = false,
}: WeekCalendarProps) {
  const days = getWeekDays(referenceDate);
  return (
    <section className="dw-glass-panel dw-week-panel p-4">
      <header className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold leading-5">{compact ? "本周日历" : "我的日程"}</h2>
          <p className="text-xs text-muted-foreground">{dateRange.formatRange(days[0], days[6])}</p>
        </div>
        {controls}
      </header>
      {!compact && <div className="grid grid-cols-7 gap-1.5">
        {days.map((date, index) => {
          const key = toDateKey(date);
          const today = todayKey === key;
          const count = dayCounts?.get(key);
          return (
            <button
              key={key}
              type="button"
              aria-label={`${key}${today ? "，今天" : ""}${count ? `，${count} 项安排` : ""}`}
              data-today={today}
              aria-pressed={selectedDate === key}
              onClick={() => onSelectDate(key)}
              className="dw-week-date flex min-h-16 min-w-0 flex-col items-center justify-center gap-0.5 rounded-[9px] py-2 text-foreground transition-colors focus-visible:outline-2 focus-visible:outline-offset-2"
            >
              <span className="text-[11px] text-muted-foreground">{weekdays[index]}</span>
              <span className="text-[19px] font-semibold tabular-nums leading-6">{date.getDate()}</span>
              <span className="dw-week-count" aria-hidden="true">
                {count ? `${count} 项` : today ? "今天" : ""}
              </span>
            </button>
          );
        })}
      </div>}
    </section>
  );
}
