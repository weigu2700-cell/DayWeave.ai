export async function GET(request: Request) {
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

  // 读取并校验时间窗口参数
  const { searchParams } = new URL(request.url);
  const windowsStart = searchParams.get("windows_start");
  const windowsEnd = searchParams.get("windows_end");

  if (!windowsStart || !windowsEnd) {
    return Response.json(
      { detail: "缺少参数 windows_start 或 windows_end" },
      { status: 422 },
    );
  }

  const query = new URLSearchParams({
    windows_start: windowsStart,
    windows_end: windowsEnd,
  });

  try {
    const response = await fetch(
      `${baseUrl}/api/v1/agenda?${query.toString()}`,
      {
        method: "GET",
        headers: { Accept: "application/json" },
        cache: "no-store",
        signal: AbortSignal.timeout(10000),
      },
    );

    // 保留 FastAPI 的状态码与 JSON 内容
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
