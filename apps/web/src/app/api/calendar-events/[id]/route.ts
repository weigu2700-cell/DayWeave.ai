import { proxyBackend } from "@/lib/api/server/bff";

type Context = { params: Promise<{ id: string }> };

async function handle(request: Request, { params }: Context) {
  const { id } = await params;
  return proxyBackend(request, "/api/v1/calendar-events/" + encodeURIComponent(id));
}

export { handle as GET, handle as PATCH, handle as DELETE };
