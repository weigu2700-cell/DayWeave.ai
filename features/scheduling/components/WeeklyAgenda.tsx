"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Skeleton } from "@/components/ui/skeleton";
import { toast } from "sonner";

import { getAgendaItems } from "@/features/agenda/api/AgendaAPI";
import type { AgendaItem } from "@/features/agenda/types";
import { getDailyAgenda } from "@/features/agenda/utils/agenda-date";
import { patchTaskStatus } from "@/features/scheduling/api/scheduling-api";
import { getWeekDays, toDateKey } from "@/features/scheduling/utils/calendar-date";

import type { TaskResponse } from "../types";

import DayAgenda from "./DayAgenda";
import WeekCalendar from "./WeekCalendar";

interface WeeklyAgendaProps {
  taskRevision?: TaskResponse | null;
  onEdit?: (taskId: string) => void;
  onTaskChanged?: (task: TaskResponse) => void;
}

export default function WeeklyAgenda({ taskRevision, onEdit, onTaskChanged }: WeeklyAgendaProps) {
  const [referenceDate, setReferenceDate] = useState<Date | null>(null);
  const [selectedDate, setSelectedDate] = useState("");
  const [items, setItems] = useState<AgendaItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [pendingTaskIds, setPendingTaskIds] = useState<Set<string>>(new Set());
  const pendingRef = useRef(new Set<string>());

  useEffect(() => {
    const today = new Date();
    setReferenceDate(today);
    setSelectedDate(toDateKey(today));
  }, []);

  useEffect(() => {
    if (!referenceDate) return;

    const days = getWeekDays(referenceDate);
    const start = days[0];
    const end = new Date(days[days.length - 1]);
    end.setDate(end.getDate() + 1);

    let cancelled = false;

    async function loadAgenda() {
      setLoading(true);
      setError(null);

      try {
        const data = await getAgendaItems(start, end);
        if (!cancelled) setItems(data);
      } catch {
        if (!cancelled) setError("日程加载失败");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    void loadAgenda();
    return () => {
      cancelled = true;
    };
  }, [referenceDate, refreshKey, taskRevision]);

  const dailyItems = useMemo(
    () => getDailyAgenda(items, selectedDate),
    [items, selectedDate],
  );

  async function handleCompleteTask(taskId: string) {
    if (pendingRef.current.has(taskId)) return;

    pendingRef.current.add(taskId);
    setPendingTaskIds(new Set(pendingRef.current));

    try {
      const task = await patchTaskStatus(taskId, "completed");
      onTaskChanged?.(task);

      toast.success("任务已完成");
      if (!onTaskChanged) setRefreshKey((key) => key + 1);
    } catch {
      toast.error("更新任务状态失败");
    } finally {
      pendingRef.current.delete(taskId);
      setPendingTaskIds(new Set(pendingRef.current));
    }
  }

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
          className="dw-glass-panel flex-1 rounded-2xl p-4"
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
          {error}，请重试。
          <button type="button" className="ml-2 underline" onClick={() => setRefreshKey((key) => key + 1)}>重新加载</button>
        </p>
      ) : (
        <DayAgenda
          selectedDate={selectedDate}
          items={dailyItems}
          pendingTaskIds={pendingTaskIds}
          onComplete={handleCompleteTask}
          onEdit={onEdit}
        />
      )}

      {loading && referenceDate && (
        <p className="text-xs text-zinc-400" role="status">
          日程加载中…
        </p>
      )}
    </div>
  );
}
