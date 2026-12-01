import { deleteJSON, getJSON, patchJSON, postJSON } from "@/lib/api/client";

export interface CalendarEventInput {
  title: string;
  description?: string | null;
  start_at: string;
  end_at: string;
}

export interface CalendarEventResponse extends CalendarEventInput {
  id: string;
  user_id: string;
}

export const getEvent = (id: string) =>
  getJSON<CalendarEventResponse>(`/api/calendar-events/${encodeURIComponent(id)}`);

export const createEvent = (data: CalendarEventInput) => postJSON<CalendarEventResponse>("/api/calendar-events", data);

export const updateEvent = (id: string, data: Partial<CalendarEventInput>) =>
  patchJSON<CalendarEventResponse>(`/api/calendar-events/${encodeURIComponent(id)}`, data);

export const deleteEvent = (id: string) => deleteJSON(`/api/calendar-events/${encodeURIComponent(id)}`);
