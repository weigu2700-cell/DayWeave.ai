import WeeklyAgenda from "@/features/scheduling/components/WeeklyAgenda";

export default function CalendarPage() {
  return (
    <section className="dw-page">
      <header className="dw-page-header">
        <div>
          <h1>日历</h1>
          <p>查看任务时间块和日历事件。</p>
        </div>
      </header>
      <WeeklyAgenda full />
    </section>
  );
}
