import { deleteJSON, getJSON, patchJSON, postJSON } from "@/lib/api/client";
import type {
  AgendaItem,
  AgendaItemDTO,
  CalendarEventInput,
  CalendarEventResponse,
  ScheduleTaskInput,
  TaskTimeBlockResponse,
} from "./types";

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

export async function getAgendaItems(start: Date, end: Date): Promise<AgendaItem[]> {
  const query = new URLSearchParams({
    windows_start: start.toISOString(),
    windows_end: end.toISOString(),
  });

  const response = await getJSON<AgendaItemDTO[]>(`/api/agenda?${query.toString()}`);

  return (response ?? []).map(toAgendaItem);
}

export async function scheduleTask(taskId: string, input: ScheduleTaskInput): Promise<TaskTimeBlockResponse> {
  return await postJSON<TaskTimeBlockResponse>(`/api/tasks/${encodeURIComponent(taskId)}/schedule`, input);
}

export const getBlock = (id: string) => getJSON<TaskTimeBlockResponse>(`/api/task-blocks/${encodeURIComponent(id)}`);

export const moveBlock = (id: string, data: { start_at: string; end_at: string }) =>
  patchJSON<TaskTimeBlockResponse>(`/api/task-blocks/${encodeURIComponent(id)}`, data);

export const cancelBlock = (id: string) => deleteJSON(`/api/task-blocks/${encodeURIComponent(id)}`);

export const getEvent = (id: string) =>
  getJSON<CalendarEventResponse>(`/api/calendar-events/${encodeURIComponent(id)}`);

export const createEvent = (data: CalendarEventInput) => postJSON<CalendarEventResponse>("/api/calendar-events", data);

export const updateEvent = (id: string, data: Partial<CalendarEventInput>) =>
  patchJSON<CalendarEventResponse>(`/api/calendar-events/${encodeURIComponent(id)}`, data);

export const deleteEvent = (id: string) => deleteJSON(`/api/calendar-events/${encodeURIComponent(id)}`);
