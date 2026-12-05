"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { CalendarDays, Check, ChevronRight, Circle, ListTodo, Loader2, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { AgendaItem } from "@/features/calendar/types";

import { TodayFocus } from "./today-focus";

interface DayAgendaProps {
  selectedDate: string;
  items: AgendaItem[];
  pendingTaskIds: Set<string>;
  onComplete: (taskId: string) => void;
  onEdit: (taskId: string) => void;
  onDetail: (item: AgendaItem) => void;
  onAdd: () => void;
  overview?: boolean;
  home?: boolean;
}

const timeFormat = new Intl.DateTimeFormat("zh-CN", { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
const dateFormat = new Intl.DateTimeFormat("zh-CN", { weekday: "long", month: "long", day: "numeric" });

function getRange(item: AgendaItem, dayStart: number, dayEnd: number) {
  const from = Math.max(Date.parse(item.startAt), dayStart);
  const to = Math.min(Date.parse(item.endAt), dayEnd);
  return {
    from,
    to,
    startLabel: timeFormat.format(from),
    endLabel: to === dayEnd ? "24:00" : timeFormat.format(to),
  };
}

function occupiedTimeLabel(ranges: ReadonlyArray<{ from: number; to: number }>) {
  const occupied: { from: number; to: number }[] = [];
  for (const { from, to } of ranges) {
    const last = occupied.at(-1);
    if (last && last.to >= from) last.to = Math.max(last.to, to);
    else occupied.push({ from, to });
  }
  const busyMinutes = Math.round(occupied.reduce((sum, entry) => sum + entry.to - entry.from, 0) / 60000);
  if (!busyMinutes) return "暂无时间占用";
  const hours = Math.floor(busyMinutes / 60);
  const minutes = busyMinutes % 60;
  return "已安排 " + [hours && `${hours} 小时`, minutes && `${minutes} 分钟`].filter(Boolean).join(" ");
}

function DayBand({
  ranges,
  dayStart,
  dayEnd,
  now,
  onDetail,
}: {
  ranges: Array<{ item: AgendaItem } & ReturnType<typeof getRange>>;
  dayStart: number;
  dayEnd: number;
  now: number;
  onDetail: (item: AgendaItem) => void;
}) {
  const ticks: { label: string; position: number }[] = [];
  for (const h of [0, 6, 12, 18, 24]) {
    const date = new Date(dayStart);
    date.setHours(h, 0, 0, 0);
    ticks.push({
      label: String(h).padStart(2, "0") + ":00",
      position: ((date.getTime() - dayStart) / (dayEnd - dayStart)) * 100,
    });
  }
  const pct = (time: number) => ((time - dayStart) / (dayEnd - dayStart)) * 100;
  const showNow = now >= dayStart && now < dayEnd;

  return (
    <div className="dw-day-band">
      <div className="dw-band-caption">
        <span>时间分布</span>
        <span>{occupiedTimeLabel(ranges)}</span>
      </div>
      <div className="dw-band-track">
        {ranges.map(({ item, from, to, startLabel, endLabel }) => (
          <button
            key={item.id}
            type="button"
            data-kind={item.type}
            data-completed={item.taskStatus === "completed"}
            style={{ left: `${pct(from)}%`, width: `${pct(to) - pct(from)}%` }}
            title={`${startLabel} – ${endLabel} · ${item.title}`}
            aria-label={`时间分布：${item.title}，${startLabel}到${endLabel}`}
            onClick={() => onDetail(item)}
          />
        ))}
        {showNow && (
          <span className="dw-band-now" style={{ left: `${pct(now)}%` }} title={`当前时间 ${timeFormat.format(now)}`} />
        )}
      </div>
      <div className="dw-band-ticks" aria-hidden="true">
        {ticks.map(({ label, position }) => (
          <span key={label} style={{ left: `${position}%` }}>
            {label}
          </span>
        ))}
      </div>
    </div>
  );
}

export default function DayAgenda({
  selectedDate,
  items,
  pendingTaskIds,
  onComplete,
  onEdit,
  onDetail,
  onAdd,
  overview,
  home = false,
}: DayAgendaProps) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 30_000);
    return () => clearInterval(timer);
  }, []);
  const day = new Date(selectedDate + "T00:00:00");
  const nextDay = new Date(day);
  nextDay.setDate(nextDay.getDate() + 1);
  const start = day.getTime();
  const end = nextDay.getTime();
  const isToday = now >= start && now < end;
  const live = isToday
    ? items.find(
        (item) => Date.parse(item.startAt) <= now && Date.parse(item.endAt) > now && item.taskStatus !== "completed",
      )
    : undefined;
  const next =
    isToday && !live
      ? items.find((item) => Date.parse(item.startAt) > now && item.taskStatus !== "completed")
      : undefined;
  const highlighted = live ?? next;
  const ranges = items.map((item) => ({ item, ...getRange(item, start, end) }));
  const focusRange = highlighted && getRange(highlighted, start, end);

  return (
    <>
      {home && (
        <TodayFocus
          item={highlighted}
          active={!!live}
          hasItems={items.length > 0}
          timeRange={focusRange && `${focusRange.startLabel} – ${focusRange.endLabel}`}
          onDetail={onDetail}
          onAdd={onAdd}
        />
      )}
      <section className="dw-glass-panel dw-day-panel" aria-labelledby="day-agenda-title">
        <header className="dw-island-header">
          <div>
            <h2 id="day-agenda-title">{home ? "今日时间线" : "当日安排"}</h2>
            {home ? (
              items.length > 0 && (
                <p>
                  {items.length} 项 · {occupiedTimeLabel(ranges)}
                </p>
              )
            ) : (
              <p>{dateFormat.format(day)}</p>
            )}
          </div>
          {home && items.length > 0 ? (
            <button type="button" className="timeline-add" onClick={onAdd}>
              <Plus size={15} /> 添加日程
            </button>
          ) : (
            <span className="dw-quiet-count">{items.length} 项</span>
          )}
        </header>
        {!home && overview && items.length > 0 && (
          <DayBand ranges={ranges} dayStart={start} dayEnd={end} now={now} onDetail={onDetail} />
        )}
        {!home && overview && highlighted && (
          <button type="button" className="dw-next-item" onClick={() => onDetail(highlighted)}>
            <span className="dw-next-label">{live ? "正在进行" : "接下来"}</span>
            <span className="min-w-0 flex-1 truncate text-left font-medium">{highlighted.title}</span>
            <time dateTime={highlighted.startAt}>{timeFormat.format(Date.parse(highlighted.startAt))}</time>
            <ChevronRight size={16} aria-hidden="true" />
          </button>
        )}
        {home && items.length === 0 ? (
          <div className="timeline-empty">
            <CalendarDays size={23} aria-hidden="true" />
            <p>排好时间的任务和日程会显示在这里。</p>
            <Link href="/tasks">
              从任务清单安排 <ChevronRight size={15} />
            </Link>
          </div>
        ) : items.length === 0 ? (
          <div className="dw-agenda-empty">
            <CalendarDays size={24} strokeWidth={1.5} aria-hidden="true" />
            <div>
              <p>这一天还没有安排</p>
              <span>
                可以新建固定事件，或
                <Link className="dw-empty-task-link" href="/tasks">
                  从任务清单安排
                </Link>
                。
              </span>
            </div>
            <Button type="button" variant="secondary" size="sm" onClick={onAdd}>
              <Plus aria-hidden="true" />
              新建日历事件
            </Button>
          </div>
        ) : (
          <ul className="dw-agenda-list">
            {ranges.map(({ item, startLabel, endLabel }) => {
              const isTask = item.type === "task_block";
              const taskId = item.taskId;
              const completed = item.taskStatus === "completed";
              const saving = !!taskId && pendingTaskIds.has(taskId);
              return (
                <li key={item.id} className="dw-agenda-entry" data-kind={item.type} data-completed={completed}>
                  <div className="dw-entry-time">
                    <time dateTime={item.startAt}>{startLabel}</time>
                    <span>{endLabel}</span>
                  </div>
                  <span className="dw-entry-marker" aria-hidden="true" />
                  <button
                    type="button"
                    className="dw-entry-title"
                    onClick={() => onDetail(item)}
                    aria-label={`日程详情：${item.title}`}
                  >
                    <span>{item.title}</span>
                    <small>{completed ? "已完成" : isTask ? "任务安排" : "日历事件"}</small>
                  </button>
                  {taskId && (
                    <div className="dw-entry-actions">
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        onClick={() => onEdit(taskId)}
                        aria-label={`任务详情：${item.title}`}
                        title="任务详情"
                      >
                        <ListTodo aria-hidden="true" />
                      </Button>
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        disabled={saving || completed}
                        onClick={() => onComplete(taskId)}
                        aria-label={completed ? `${item.title}已完成` : `完成任务：${item.title}`}
                        title={completed ? "已完成" : "完成任务"}
                      >
                        {saving ? (
                          <Loader2 className="animate-spin motion-reduce:animate-none" aria-hidden="true" />
                        ) : completed ? (
                          <Check aria-hidden="true" />
                        ) : (
                          <Circle aria-hidden="true" />
                        )}
                      </Button>
                    </div>
                  )}
                  {!isTask && <ChevronRight className="mr-2 text-[var(--dw-muted)]" size={16} aria-hidden="true" />}
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </>
  );
}
