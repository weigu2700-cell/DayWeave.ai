const ALLOWED_STATUSES = new Set([
  "pending",
  "in_progress",
  "completed",
  "cancelled",
]);

export async function PATCH(
  request: Request,
  { params }: { params: Promise<{ taskId: string }> },
) {
  if (process.env.NODE_ENV !== "development") {
    return Response.json(
      { detail: "Authentication is not configured" },
      { status: 503 },
    );
  }

  const baseUrl = process.env.FASTAPI_BASE_URL;
  if (!baseUrl) {
    return Response.json(
      { detail: "FastAPI address is not configured" },
      { status: 500 },
    );
  }

  const { taskId } = await params;
  const url = new URL(request.url);
  let status = url.searchParams.get("task_status")
    ?? url.searchParams.get("status");

  if (!status && request.headers.get("content-type")?.includes("json")) {
    try {
      const body = (await request.json()) as { status?: unknown };
      if (typeof body.status === "string") {
        status = body.status;
      }
    } catch {
      // 请求体不是合法 JSON 时按缺少参数处理
    }
  }

  if (!status || !ALLOWED_STATUSES.has(status)) {
    return Response.json(
      { detail: "缺少或非法的 status 参数" },
      { status: 422 },
    );
  }

  const query = new URLSearchParams({ task_status: status });

  try {
    const response = await fetch(
      `${baseUrl}/api/v1/tasks/${encodeURIComponent(taskId)}/status?${query.toString()}`,
      {
        method: "PATCH",
        headers: { Accept: "application/json" },
        cache: "no-store",
        signal: AbortSignal.timeout(10000),
      },
    );

    return new Response(await response.text(), {
      status: response.status,
      headers: {
        "Content-Type":
          response.headers.get("content-type") ?? "application/json",
        "Cache-Control": "no-store",
      },
    });
  } catch {
    return Response.json(
      { detail: "未能连接到FastAPI" },
      { status: 502 },
    );
  }
}
