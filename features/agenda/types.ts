export interface AgendaItem {
  id: string;

  type: "task_block" | "calendar_event";

  title: string;

  startAt: string;
  endAt: string;
}
