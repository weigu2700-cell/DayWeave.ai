import { proxyBackend } from "@/http/server/bff";

export function POST(request: Request) {
  return proxyBackend(request, "/api/v1/calendar-events");
}
