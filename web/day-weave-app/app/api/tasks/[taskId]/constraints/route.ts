import { proxyBackend } from "@/lib/api/server/bff";

export async function PATCH(request: Request, { params }: { params: Promise<{ taskId: string }> }) {
  const { taskId } = await params;
  return proxyBackend(request, `/api/v1/tasks/${encodeURIComponent(taskId)}/constraints`);
}
