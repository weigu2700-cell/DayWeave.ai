type TaskRouteContext = { params: Promise<{ taskId: string }> };

async function proxyTask(
  request: Request,
  { params }: TaskRouteContext,
  method: "GET" | "PATCH",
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
  try {
    const response = await fetch(
      `${baseUrl}/api/v1/tasks/${encodeURIComponent(taskId)}`,
      {
        method,
        headers: { "Content-Type": "application/json" },
        body: method === "PATCH" ? await request.text() : undefined,
        cache: "no-store",
        signal: AbortSignal.timeout(10000),
      },
    );

    return new Response(await response.text(), {
      status: response.status,
      headers: {
        "Content-Type": response.headers.get("content-type") ?? "application/json",
        "Cache-Control": "no-store",
      },
    });
  } catch {
    return Response.json({ detail: "未能连接到FastAPI" }, { status: 502 });
  }
}

export function PATCH(request: Request, context: TaskRouteContext) {
  return proxyTask(request, context, "PATCH");
}

export function GET(request: Request, context: TaskRouteContext) {
  return proxyTask(request, context, "GET");
}
