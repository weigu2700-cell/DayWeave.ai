"use client";

import { useEffect, useMemo, useState } from "react";
import { Skeleton } from "@/components/ui/skeleton";

import { getAgendaItems } from "@/features/agenda/api/AgendaAPI";
import type { AgendaItem } from "@/features/agenda/types";
import { getDailyAgenda } from "@/features/agenda/utils/agenda-date";
import { getWeekDays, toDateKey } from "@/features/scheduling/utils/calendar-date";

import DayAgenda from "./DayAgenda";
import WeekCalendar from "./WeekCalendar";

export default function WeeklyAgenda() {
  const [referenceDate, setReferenceDate] = useState<Date | null>(null);
  const [selectedDate, setSelectedDate] = useState("");
  const [items, setItems] = useState<AgendaItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const today = new Date();
    setReferenceDate(today);
    setSelectedDate(toDateKey(today));
  }, []);

   useEffect(() => {
    if (!referenceDate) return;

    const days = getWeekDays(referenceDate);
    const start = days[0];

    const end = new Date(days[6]);
    end.setDate(end.getDate() + 1);

    let cancelled = false;

    async function loadAgenda() {
      setLoading(true);
      setError(null);

      try {
        const data = await getAgendaItems(start, end);

        if (!cancelled) {
          setItems(data);
        }
      } catch {
        if (!cancelled) {
          setError("日程加载失败");
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    void loadAgenda();

    return () => {
      cancelled = true;
    };
  }, [referenceDate]);

  const dailyItems = useMemo(
    () => getDailyAgenda(items, selectedDate),
    [items, selectedDate],
  );

  return (
    <div className="flex w-full flex-col gap-4">
      {referenceDate ? (
        <WeekCalendar
          referenceDate={referenceDate}
          selectedDate={selectedDate}
          onSelectDate={setSelectedDate}
        />
      ) : (
        <section
          className="dw-glass-panel rounded-2xl p-4"
          aria-busy="true"
          aria-label="正在加载周日历"
        >
          <header className="mb-5">
            <h2 className="text-lg font-semibold text-zinc-900">我的日程</h2>
            <p className="mt-1 text-xs text-zinc-500">正在获取本地日期…</p>
          </header>
          <div className="grid grid-cols-7 gap-2" aria-hidden="true">
            {Array.from({ length: 7 }, (_, index) => (
              <Skeleton key={index} className="dw-glass-skeleton h-20 rounded-xl" />
            ))}
          </div>
        </section>
      )}

      {error ? (
        <p className="text-sm text-red-600" role="alert">
          {error}
        </p>
      ) : (
        <DayAgenda selectedDate={selectedDate} items={dailyItems} />
      )}

      {loading && referenceDate && (
        <p className="text-xs text-zinc-400" role="status">
          日程加载中…
        </p>
      )}
    </div>
  );
}
