import { proxyPlanning } from "../../proxy-planning";

type Context = { params: Promise<{ id: string }> };

async function handle(request: Request, { params }: Context) {
  const { id } = await params;
  return proxyPlanning(request, "calendar-events/" + encodeURIComponent(id));
}

export { handle as GET, handle as PATCH, handle as DELETE };
