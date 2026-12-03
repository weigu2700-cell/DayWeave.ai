import { bffAccessError, bffError, proxyBackend } from "@/lib/api/server/bff";

const ALLOWED_STATUSES = new Set(["pending", "in_progress", "completed", "cancelled"]);

export async function PATCH(request: Request, { params }: { params: Promise<{ taskId: string }> }) {
  // proxyBackend 内部也会校验；这里提前拦截，避免先解析请求体与参数。
  const accessError = bffAccessError(request);
  if (accessError) return accessError;

  const { taskId } = await params;
  const { searchParams } = new URL(request.url);
  let status = searchParams.get("task_status") ?? searchParams.get("status");

  if (!status && request.headers.get("content-type")?.toLowerCase().includes("json")) {
    try {
      const body: unknown = await request.json();
      if (typeof body === "object" && body !== null && "status" in body && typeof body.status === "string") {
        status = body.status;
      }
    } catch {
      return bffError(422, "缺少或非法的 status 参数");
    }
  }

  if (!status || !ALLOWED_STATUSES.has(status)) return bffError(422, "缺少或非法的 status 参数");

  // FastAPI expects a query parameter here even if the browser sent JSON.
  const query = new URLSearchParams({ task_status: status });
  return proxyBackend(request, `/api/v1/tasks/${encodeURIComponent(taskId)}/status?${query}`, { forwardBody: false });
}
