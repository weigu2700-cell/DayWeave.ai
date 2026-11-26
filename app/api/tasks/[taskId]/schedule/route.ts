import { proxyBackend } from "@/http/server/bff";

export async function POST(request: Request, { params }: { params: Promise<{ taskId: string }> }) {
  const { taskId } = await params;
  return proxyBackend(request, `/api/v1/tasks/${encodeURIComponent(taskId)}/schedule`);
}
