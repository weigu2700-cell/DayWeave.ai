"use client";

import { useEffect, useState } from "react";
import { CalendarPlus, ChevronLeft, ChevronRight } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import DataState from "@/components/workspace/data-state";
import { getAgendaItems } from "@/features/agenda/api/AgendaAPI";
import { planningError } from "@/features/agenda/api/planning-api";
import AgendaItemDialog from "@/features/agenda/components/AgendaItemDialog";
import type { AgendaItem } from "@/features/agenda/types";
import { getDailyAgenda } from "@/features/agenda/utils/agenda-date";
import { notifyBusinessChanged, useBusinessRevision } from "@/features/agenda/utils/business-events";
import { patchTaskStatus } from "../api/scheduling-api";
import { getWeekDays, toDateKey } from "../utils/calendar-date";
import TaskEditDialog from "./TaskEditDialog";
import DayAgenda from "./DayAgenda";
import WeekCalendar from "./WeekCalendar";
import WeekTimeGrid from "./WeekTimeGrid";

function localDay(day: string) {
  return new Date(day + "T12:00:00");
}

export default function WeeklyAgenda({
  initialDate,
  full = false,
  onDateChange,
}: {
  initialDate?: string;
  full?: boolean;
  onDateChange?: (day: string) => void;
}) {
  const revision = useBusinessRevision();
  const [selection, setSelection] = useState<string>();
  const [view, setView] = useState<"day" | "week">(full ? "week" : "day");
  const [result, setResult] = useState<{ key: string; items?: AgendaItem[]; error?: string }>();
  const [retry, setRetry] = useState(0);
  const [editing, setEditing] = useState<string | null>(null);
  const [detail, setDetail] = useState<{ kind: "calendar-events" | "task-blocks"; id?: string; title?: string } | null>(
    null,
  );
  const [pending, setPending] = useState<Set<string>>(new Set());
  useEffect(() => {
    // Resolve the initial date in the browser's timezone after hydration.
    const timer = setTimeout(() => {
      const day = initialDate ?? toDateKey(new Date());
      setSelection(day);
      onDateChange?.(day);
    }, 0);
    return () => clearTimeout(timer);
  }, [initialDate, onDateChange]);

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

  async function complete(id: string) {
    if (pending.has(id)) return;
    setPending((ids) => new Set(ids).add(id));
    try {
      await patchTaskStatus(id, "completed");
      toast.success("任务已完成");
      notifyBusinessChanged();
    } catch (err) {
      toast.error(planningError(err));
    } finally {
      setPending((ids) => new Set([...ids].filter((value) => value !== id)));
    }
  }

  if (!selection) return <DataState loading />;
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

  return (
    <div className="min-w-0 space-y-4">
      <WeekCalendar
        selectedDate={selection}
        referenceDate={date}
        todayKey={today}
        onSelectDate={selectDay}
        dayCounts={dayCounts}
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
              <div className="flex items-center gap-0.5 rounded-[9px] bg-zinc-100 p-0.5">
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
        <div className="dw-glass-panel rounded-2xl p-4">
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
            pendingTaskIds={pending}
            onComplete={complete}
            onEdit={setEditing}
            onDetail={openDetail}
            onAdd={openCreate}
            overview={!full || view === "day"}
          />
        </>
      )}
      {detail && (
        <AgendaItemDialog key={detail.id ?? "new-event"} {...detail} day={selection} onClose={() => setDetail(null)} />
      )}
      {editing && (
        <TaskEditDialog
          taskId={editing}
          key={editing}
          onClose={() => setEditing(null)}
          onSaved={(_, result) => {
            setEditing(null);
            notifyBusinessChanged();
            toast.success(result?.schedule_invalidated ? "修改已保存，请重新安排任务" : "修改已保存");
          }}
        />
      )}
    </div>
  );
}
