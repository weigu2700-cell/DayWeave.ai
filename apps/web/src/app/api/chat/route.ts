import { proxyBackend } from "@/lib/api/server/bff";

/**
 * 透传 FastAPI 的 POST /api/v1/agent/run。
 * 请求与响应契约见 `@/types/api` 的 AgentRunRequest / AgentRunResponse。
 */
export function POST(request: Request) {
  return proxyBackend(request, "/api/v1/agent/run");
}
