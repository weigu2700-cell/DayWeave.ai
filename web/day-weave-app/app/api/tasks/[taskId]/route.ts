import { proxyBackend } from "@/lib/api/server/bff";

async function handle(request: Request, { params }: { params: Promise<{ taskId: string }> }) {
  const { taskId } = await params;
  return proxyBackend(request, `/api/v1/tasks/${encodeURIComponent(taskId)}`);
}

export { handle as GET, handle as PATCH };
