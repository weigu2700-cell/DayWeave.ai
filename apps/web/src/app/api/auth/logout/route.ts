import { backendFetch, BackendRequestError } from "@/lib/api/server/backend-fetch";
import { bffAccessError, bffError, bffFailure } from "@/lib/api/server/bff";
import { clearSessionCookie } from "@/lib/api/server/session";

export async function POST(request: Request) {
  const accessError = bffAccessError(request);
  if (accessError) return accessError;

  try {
    const response = await backendFetch("/api/v1/auth/logout", { method: "POST", signal: request.signal });
    if (response.status !== 204 && response.status !== 401) return bffError(502, "退出失败，请重试");
  } catch (error) {
    // A missing local session is already logged out.
    if (!(error instanceof BackendRequestError && error.status === 401)) return bffFailure(error, request.signal);
  }

  await clearSessionCookie();
  return new Response(null, { status: 204, headers: { "Cache-Control": "no-store" } });
}
