import WorkspaceAgenda from "../_components/workspace-agenda";

export const metadata = { title: "日历" };

export default function CalendarPage() {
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
