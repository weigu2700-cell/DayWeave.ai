
export async function POST(request: Request) {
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

  try {
    const response = await fetch(
      `${baseUrl}/api/v1/tasks`,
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
      { detail: "未能连接到FastAPI" },
      { status: 502 },
    );
  }
}

export async function GET() {
  if (process.env.NODE_ENV !== "development") {
    return Response.json(
      { detail: "Authentication is not configured" },
      { status: 503 },
    );
  }

  const baseUrl = process.env.FASTAPI_BASE_URL;

  if (!baseUrl) {
    return Response.json(
      { detail: "FastAPI 地址错误" },
      { status: 500 },
    );
  }

  try{
     const response = await fetch(
       `${baseUrl}/api/v1/tasks`,
       {
         method: "GET",
         headers: {
           "Content-Type": "application/json",
         },
         cache: "no-store",
         signal: AbortSignal.timeout(10000),
       })

    return new Response(await response.text(), {
      status: response.status,
      headers: {
        "Content-Type":
          response.headers.get("content-type") ??
          "application/json",
        "Cache-Control": "no-store",
      },
    })

  }catch {
     return Response.json(
      { detail: "未能连接到FastAPI" },
      { status: 502 },
    );
  }
}