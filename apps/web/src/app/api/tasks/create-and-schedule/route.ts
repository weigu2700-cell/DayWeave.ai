import { proxyBackend } from "@/lib/api/server/bff";

export async function POST(request: Request) {
  return proxyBackend(request, "/api/v1/tasks/create-and-schedule", {
    forwardIdempotencyKey: true,
  });
}
