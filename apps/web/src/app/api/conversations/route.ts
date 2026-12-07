import { proxyBackend } from "@/lib/api/server/bff";

export function GET(request: Request) {
  return proxyBackend(request, "/api/v1/conversations");
}

export function POST(request: Request) {
  return proxyBackend(request, "/api/v1/conversations");
}
