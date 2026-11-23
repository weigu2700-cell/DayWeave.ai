import { getJSON } from "../../api/request";
import type { AgendaItem } from "@/features/agenda/types";

interface AgendaItemResponse {
  id: string;
  type: "task_block" | "calendar_event";
  title: string;
  start_time: string;
  end_time: string;
}

export async function getAgendaItems(
  start: Date,
  end: Date,
): Promise<AgendaItem[]> {
  const query = new URLSearchParams({
    windows_start: start.toISOString(),
    windows_end: end.toISOString(),
  });

  const response = await getJSON<AgendaItemResponse[]>(
    `/api/agenda?${query.toString()}`,
  );

  return (response ?? []).map((item) => ({
    id: item.id,
    type: item.type,
    title: item.title,
    startAt: item.start_time,
    endAt: item.end_time,
  }));
}
