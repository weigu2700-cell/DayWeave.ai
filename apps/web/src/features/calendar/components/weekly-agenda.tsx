"use client";

import { useEffect, useState } from "react";
import { CalendarPlus, ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import DataState from "@/components/ui/data-state";
import { getAgendaItems } from "@/features/calendar/api";
import type { AgendaItem } from "@/features/calendar/types";
import { getDailyAgenda } from "../utils";
import { useBusinessRevision } from "@/hooks/planning-refresh";
import { getWeekDays, toDateKey } from "@/lib/datetime";
import AgendaItemDialog from "./agenda-item-dialog";
import DayAgenda from "./day-agenda";
import WeekCalendar from "./week-calendar";
import WeekTimeGrid from "./week-time-grid";

function localDay(day: string) {
  return new Date(day + "T12:00:00");
}

export default function WeeklyAgenda({
  initialDate,
  full = false,
  home = false,
  onDateChange,
  pendingTaskIds,
  onCompleteTask,
  onEditTask,
}: {
  initialDate?: string;
  full?: boolean;
  home?: boolean;
  onDateChange?: (day: string) => void;
  pendingTaskIds: Set<string>;
  onCompleteTask: (id: string) => void;
  onEditTask: (id: string) => void;
}) {
  const revision = useBusinessRevision();
  const [selection, setSelection] = useState<string>();
  const [view, setView] = useState<"day" | "week">(full || home ? "week" : "day");
  const [result, setResult] = useState<{ key: string; items?: AgendaItem[]; error?: string }>();
  const [retry, setRetry] = useState(0);
  const [detail, setDetail] = useState<{ kind: "calendar-events" | "task-blocks"; id?: string; title?: string } | null>(
    null,
  );
  useEffect(() => {
    // Resolve the initial date in the browser's timezone after hydration.
    const updateDay = () => {
      const day = initialDate ?? toDateKey(new Date());
      setSelection(day);
      onDateChange?.(day);
    };
    const timer = setTimeout(updateDay, 0);
    // The today view follows the local date if the workspace stays open overnight.
    const midnightCheck = home ? setInterval(updateDay, 60_000) : undefined;
    return () => { clearTimeout(timer); clearInterval(midnightCheck); };
  }, [initialDate, onDateChange, home]);

  const weekStart = selection ? toDateKey(getWeekDays(localDay(selection))[0]) : "";
  const key = weekStart + ":" + revision + ":" + retry;

  useEffect(() => {
    if (!weekStart) return;
    const start = new Date(weekStart + "T00:00:00");
    const end = new Date(start);
    end.setDate(end.getDate() + 7);
    let active = true;
    void getAgendaItems(start, end)
      .then((items) => {
        if (active) setResult({ key, items });
      })
      .catch(() => {
        if (active) setResult({ key, error: "日程加载失败" });
      });
    return () => {
      active = false;
    };
  }, [weekStart, key]);

  function selectDay(day: string) {
    setSelection(day);
    onDateChange?.(day);
  }

  function shift(days: number) {
    if (!selection) return;
    const date = localDay(selection);
    date.setDate(date.getDate() + days);
    selectDay(toDateKey(date));
  }

  if (!selection) {
    return (
      <div className="dw-agenda-loading dw-glass-panel p-4">
        <DataState loading />
      </div>
    );
  }
  const date = localDay(selection);
  const items = result?.items ?? [];
  const hasResult = result?.key === key && !!result.items;
  const today = toDateKey(new Date());
  const dayCounts = hasResult
    ? new Map(
        getWeekDays(date).map((day) => {
          const dateKey = toDateKey(day);
          return [dateKey, getDailyAgenda(items, dateKey).length];
        }),
      )
    : undefined;
  const openCreate = () => setDetail({ kind: "calendar-events" });

  function openDetail(item: AgendaItem) {
    setDetail({ kind: item.type === "task_block" ? "task-blocks" : "calendar-events", id: item.id, title: item.title });
  }

  if (home) {
    return (
      <>
        {!hasResult ? (
          <div className="dw-agenda-loading dw-glass-panel p-4">
            <DataState loading={result?.key !== key} error={result?.key === key ? result.error : undefined} onRetry={() => setRetry((value) => value + 1)} />
          </div>
        ) : (
          <DayAgenda selectedDate={selection} items={getDailyAgenda(items, selection)} pendingTaskIds={pendingTaskIds}
            onComplete={onCompleteTask} onEdit={onEditTask} onDetail={openDetail} onAdd={openCreate} overview />
        )}
        {detail && <AgendaItemDialog key={detail.id ?? "new-event"} {...detail} day={selection} onClose={() => setDetail(null)} />}
      </>
    );
  }

  return (
    <div className="dw-agenda-content grid min-w-0 gap-4">
      <WeekCalendar
        selectedDate={selection}
        referenceDate={date}
        todayKey={today}
        onSelectDate={selectDay}
        dayCounts={dayCounts}
        compact={home}
        controls={
          <div className="dw-appointment-controls flex flex-wrap items-center gap-1.5">
            <Button type="button" size="icon-sm" variant="ghost" onClick={() => shift(-7)} aria-label="上一周">
              <ChevronLeft />
            </Button>
            <Button type="button" size="sm" variant="secondary" onClick={() => selectDay(today)}>
              返回今天
            </Button>
            <Button type="button" size="icon-sm" variant="ghost" onClick={() => shift(7)} aria-label="下一周">
              <ChevronRight />
            </Button>
            {full && (
              <div className="flex items-center gap-0.5 rounded-[9px] bg-muted p-0.5">
                <Button
                  type="button"
                  size="sm"
                  variant={view === "day" ? "secondary" : "ghost"}
                  aria-pressed={view === "day"}
                  onClick={() => setView("day")}
                >
                  日视图
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant={view === "week" ? "secondary" : "ghost"}
                  aria-pressed={view === "week"}
                  onClick={() => setView("week")}
                >
                  周视图
                </Button>
              </div>
            )}
            <Button type="button" size="sm" onClick={openCreate}>
              <CalendarPlus aria-hidden="true" />
              新建事件
            </Button>
          </div>
        }
      />
      {!hasResult ? (
        <div className="dw-agenda-loading dw-glass-panel rounded-2xl p-4">
          <DataState
            loading={result?.key !== key}
            error={result?.key === key ? result.error : undefined}
            onRetry={() => setRetry((value) => value + 1)}
          />
        </div>
      ) : (
        <>
          {view === "week" && (
            <WeekTimeGrid
              days={getWeekDays(date)}
              items={items}
              selected={selection}
              onSelect={selectDay}
              onDetail={openDetail}
            />
          )}
          <DayAgenda
            selectedDate={selection}
            items={getDailyAgenda(items, selection)}
            pendingTaskIds={pendingTaskIds}
            onComplete={onCompleteTask}
            onEdit={onEditTask}
            onDetail={openDetail}
            onAdd={openCreate}
            overview={!full || view === "day"}
          />
        </>
      )}
      {detail && (
        <AgendaItemDialog key={detail.id ?? "new-event"} {...detail} day={selection} onClose={() => setDetail(null)} />
      )}
    </div>
  );
}
