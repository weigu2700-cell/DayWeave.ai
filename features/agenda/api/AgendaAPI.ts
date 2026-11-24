import { getJSON } from "../../api/request";
import type { AgendaItem, AgendaItemDTO } from "@/features/agenda/types";

function toAgendaItem(dto: AgendaItemDTO): AgendaItem {
  return {
    id: dto.id,
    type: dto.type,
    title: dto.title,
    startAt: dto.start_time,
    endAt: dto.end_time,
    taskId: dto.task_id,
    taskStatus: dto.task_status,
  };
}

export async function getAgendaItems(
  start: Date,
  end: Date,
): Promise<AgendaItem[]> {
  const query = new URLSearchParams({
    windows_start: start.toISOString(),
    windows_end: end.toISOString(),
  });

  const response = await getJSON<AgendaItemDTO[]>(
    `/api/agenda?${query.toString()}`,
  );

  return (response ?? []).map(toAgendaItem);
}
