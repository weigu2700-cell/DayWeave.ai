
"use client";

import {
  getWeekDays,
  toDateKey,
} from "../utils/calendar-date";

interface WeekCalendarProps {
  selectedDate: string;
  onSelectDate: (date: string) => void;
  referenceDate: Date;
}

const WEEKDAY_LABELS = [
  "一", "二", "三", "四", "五", "六", "日"
];

export default function WeekCalendar({
  selectedDate,
  onSelectDate,
  referenceDate,
}: WeekCalendarProps) {
  const days = getWeekDays(referenceDate);
  const todayKey = toDateKey(referenceDate);

  return (
    <section className="rounded-2xl bg-white p-4 dw-glass-panel">
      <header className="mb-5">
        <h2 className="text-lg font-semibold text-zinc-900">
          我的日程
        </h2>

        <p className="mt-1 text-xs text-zinc-500">
          选择日期查看当天安排
        </p>
      </header>

      <div className="grid grid-cols-7 gap-2 ">
        {days.map((date, index) => {
          const dateKey = toDateKey(date);

          const isSelected = selectedDate === dateKey;
          const isToday = todayKey === dateKey;

          return (
            <button
              key={dateKey}
              type="button"
              aria-label={`${dateKey}${isToday ? "，今天" : ""}`}
              aria-pressed={isSelected}
              onClick={() => onSelectDate(dateKey)}
              className={`
                dw-glass-panel
                flex min-w-0 flex-col items-center
                justify-center gap-2 rounded-xl
                px-1 py-2 transition-colors
                focus-visible:outline-none
                focus-visible:ring-2 focus-visible:ring-zinc-400

                ${
                  isSelected
                    ? "bg-zinc-900 text-orange-400"
                    : "bg-zinc-50 text-zinc-700 hover:bg-zinc-100"
                }
              `}
            >
              <span className="text-xs">
                {WEEKDAY_LABELS[index]}
              </span>

              <span className="text-base font-semibold">
                {date.getDate()}
              </span>

              <span
                className={`
                  h-1.5 w-1.5 rounded-full
                  ${
                    isToday
                      ? isSelected
                        ? "bg-white"
                        : "bg-orange-500"
                      : "bg-transparent"
                  }
                `}
              />
            </button>
          );
        })}
      </div>
    </section>
  );
}
