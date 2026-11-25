export async function proxyPlanning(request: Request, path: string) {
  if (process.env.NODE_ENV !== "development")
    return Response.json({ detail: "Authentication is not configured" }, { status: 503 });
  const baseUrl = process.env.FASTAPI_BASE_URL;
  if (!baseUrl) return Response.json({ detail: "FastAPI address is not configured" }, { status: 500 });
  try {
    const response = await fetch(`${baseUrl}/api/v1/${path}`, {
      method: request.method,
      headers: { "Content-Type": "application/json" },
      body: ["POST", "PATCH"].includes(request.method) ? await request.text() : undefined,
      cache: "no-store",
      signal: AbortSignal.timeout(10000),
    });
    return new Response(response.status === 204 ? null : await response.text(), {
      status: response.status,
      headers: {
        "Content-Type": response.headers.get("content-type") ?? "application/json",
        "Cache-Control": "no-store",
      },
    });
  } catch {
    return Response.json({ detail: "未能连接到 FastAPI" }, { status: 502 });
  }
}
