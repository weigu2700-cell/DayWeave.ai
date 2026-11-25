import { proxyPlanning } from "../proxy-planning";

export function POST(request: Request) {
  return proxyPlanning(request, "calendar-events");
}
