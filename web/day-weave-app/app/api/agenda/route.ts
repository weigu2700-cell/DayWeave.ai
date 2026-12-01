import { bffAccessError, bffError, proxyBackend } from "@/lib/api/server/bff";

export function GET(request: Request) {
  const accessError = bffAccessError(request);
  if (accessError) return accessError;

  const { searchParams } = new URL(request.url);
  const windowsStart = searchParams.get("windows_start");
  const windowsEnd = searchParams.get("windows_end");
  if (!windowsStart || !windowsEnd) return bffError(422, "缺少参数 windows_start 或 windows_end");

  const query = new URLSearchParams({ windows_start: windowsStart, windows_end: windowsEnd });
  return proxyBackend(request, `/api/v1/agenda?${query}`);
}
