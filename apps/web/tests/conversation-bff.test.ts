import { afterEach, beforeEach, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ backendFetch: vi.fn() }));
vi.mock("server-only", () => ({}));
vi.mock("@/lib/api/server/backend-fetch", () => ({
  backendFetch: mocks.backendFetch,
  BackendRequestError: class extends Error {
    constructor(
      public status: number,
      message: string,
    ) {
      super(message);
    }
  },
}));

import { GET, POST } from "@/app/api/conversations/route";
import { GET as messages } from "@/app/api/conversations/[conversationId]/messages/route";
import { POST as run } from "@/app/api/conversations/[conversationId]/runs/route";

beforeEach(() => {
  vi.resetAllMocks();
  vi.stubEnv("NODE_ENV", "development");
  vi.stubEnv("APP_ORIGIN", "http://localhost:3000");
  mocks.backendFetch.mockResolvedValue(
    new Response("{}", { status: 200, headers: { "Content-Type": "application/json" } }),
  );
});
afterEach(() => vi.unstubAllEnvs());

it("会话读取和运行使用同源 BFF，运行使用独立超时并保留状态", async () => {
  await GET(new Request("http://localhost:3000/api/conversations"));
  expect(mocks.backendFetch.mock.calls[0][0]).toBe("/api/v1/conversations");
  await messages(new Request("http://localhost:3000/api/conversations/x/messages"), {
    params: Promise.resolve({ conversationId: "x/y" }),
  });
  expect(mocks.backendFetch.mock.calls[1][0]).toBe("/api/v1/conversations/x%2Fy/messages");
  const response = await run(
    new Request("http://localhost:3000/api/conversations/x/runs", {
      method: "POST",
      headers: { Origin: "http://localhost:3000", Authorization: "Bearer untrusted" },
      body: '{"message":"你好"}',
    }),
    { params: Promise.resolve({ conversationId: "x" }) },
  );
  expect(response.status).toBe(200);
  const [path, options] = mocks.backendFetch.mock.calls[2];
  expect(path).toBe("/api/v1/conversations/x/runs");
  expect(options.timeoutMs).toBe(210_000);
  expect(options.headers.has("Authorization")).toBe(false);
});

it("会话创建拒绝非同源请求", async () => {
  const response = await POST(
    new Request("http://localhost:3000/api/conversations", {
      method: "POST",
      headers: { Origin: "https://other.example" },
      body: "{}",
    }),
  );
  expect(response.status).toBe(403);
  expect(mocks.backendFetch).not.toHaveBeenCalled();
});
