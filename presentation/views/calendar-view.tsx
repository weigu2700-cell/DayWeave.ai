import WorkspaceAgenda from "../workspace/workspace-agenda";

export default function CalendarView() {
  return (
    <section className="dw-page">
      <header className="dw-page-header">
        <div>
          <h1>日历</h1>
          <p>查看任务时间块和日历事件。</p>
        </div>
      </header>
      <WorkspaceAgenda full />
    </section>
  );
}
