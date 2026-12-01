import { parseLoginResponse } from "@/features/auth/server/login-response";
import { setSessionCookie } from "@/lib/api/server/session";
import { backendFetch } from "@/lib/api/server/backend-fetch";
import { bffAccessError, bffError, bffFailure } from "@/lib/api/server/bff";

export async function POST(request: Request) {
  const accessError = bffAccessError(request);
  if (accessError) return accessError;

  const contentType = request.headers.get("content-type")?.split(";")[0].trim().toLowerCase();
  if (contentType !== "application/json") return bffError(415, "不支持的请求格式");

  let data: unknown;

  try {
    data = await request.json();
  } catch {
    return bffError(400, "请求体格式错误");
  }

  let response: Response;

  try {
    response = await backendFetch("/api/v1/auth/login", {
      auth: false,
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
      signal: request.signal,
    });
  } catch (error) {
    return bffFailure(error, request.signal);
  }

  if (!response.ok) {
    switch (response.status) {
      case 401:
        return bffError(401, "邮箱或密码错误");
      case 422:
        return bffError(422, "登录参数不合法");
      case 429: {
        const result = bffError(429, "登录请求过于频繁，请稍后重试");
        const retryAfter = response.headers.get("retry-after");
        if (retryAfter) result.headers.set("Retry-After", retryAfter);
        return result;
      }
      default:
        return bffError(502, "认证服务异常");
    }
  }

  let result: ReturnType<typeof parseLoginResponse>;

  try {
    result = parseLoginResponse(await response.json());
  } catch {
    return bffError(502, "认证服务响应异常");
  }

  try {
    await setSessionCookie(result.accessToken, result.expiresAt);
  } catch {
    return bffError(500, "无法建立登录会话");
  }

  return Response.json({ user: result.publicUser }, { headers: { "Cache-Control": "no-store" } });
}
