import { proxyBackend } from "@/lib/api/server/bff";

export function POST(request: Request) {
  return proxyBackend(request, "/api/v1/calendar-events");
}
