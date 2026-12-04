import { describe, expect, it, vi } from "vitest";
import { ApiClientError, createApiClient } from "@dayweave/api-client";

describe("共享 API 客户端", () => {
  it("使用注入的地址、认证和传输发送请求", async () => {
    const transport = vi.fn().mockResolvedValue({ ok: true, status: 200, statusText: "OK", text: async () => '{"id":"1"}' });
    const client = createApiClient({ baseUrl: "https://api.example/", fetch: transport, auth: async () => "session" });
    expect(await client.request("/api/v1/tasks", { method: "POST", body: { title: "读书" } })).toEqual({ id: "1" });
    expect(transport).toHaveBeenCalledWith("https://api.example/api/v1/tasks", {
      method: "POST", headers: { Accept: "application/json", Authorization: "Bearer session", "Content-Type": "application/json" }, body: '{"title":"读书"}',
    });
  });

  it("编码路径参数与查询参数", async () => {
    const transport = vi.fn().mockResolvedValue({ ok: true, status: 200, statusText: "OK", text: async () => "{}" });
    const client = createApiClient({ baseUrl: "https://api.example", fetch: transport });
    await client.request("/api/v1/tasks/{task_id}", { pathParams: { task_id: "a/b" }, query: { page: 1, name: "中文" } });
    expect(transport.mock.calls[0][0]).toBe("https://api.example/api/v1/tasks/a%2Fb?page=1&name=%E4%B8%AD%E6%96%87");
  });

  it("保留后端状态与错误详情", async () => {
    const client = createApiClient({ baseUrl: "", fetch: async () => ({ ok: false, status: 409, statusText: "Conflict", text: async () => '{"detail":"冲突"}' }) });
    await expect(client.request("/api/v1/tasks")).rejects.toMatchObject({ status: 409, detail: "冲突" } satisfies Partial<ApiClientError>);
  });

  it("正确处理空响应", async () => {
    const client = createApiClient({ baseUrl: "", fetch: async () => ({ ok: true, status: 204, statusText: "", text: async () => "" }) });
    await expect(client.request("/api/v1/tasks")).resolves.toBeNull();
  });
});
