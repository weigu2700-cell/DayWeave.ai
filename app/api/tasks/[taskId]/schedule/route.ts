
export async function POST(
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

  try {
    const response = await fetch(
      `${baseUrl}/api/v1/tasks/${encodeURIComponent(taskId)}/schedule`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: await request.text(),
        cache: "no-store",
        signal: AbortSignal.timeout(10000),
      },
    );

    return new Response(await response.text(), {
      status: response.status,
      headers: {
        "Content-Type":
          response.headers.get("content-type") ??
          "application/json",
        "Cache-Control": "no-store",
      },
    });
  } catch {
    return Response.json(
      { detail: "Unable to reach FastAPI" },
      { status: 502 },
    );
  }
}
