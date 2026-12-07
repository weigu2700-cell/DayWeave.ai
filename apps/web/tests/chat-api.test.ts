import { afterEach, expect, it, vi } from "vitest";
import { sendChat } from "@/features/chat/api/chat-api";

afterEach(() => vi.unstubAllGlobals());

it("仅向同源会话运行接口发送当前消息及日期排程", async () => {
  const fetchMock = vi.fn().mockResolvedValue({ ok: true, text: async () => "{}" });
  vi.stubGlobal("fetch", fetchMock);
  const controller = new AbortController();
  await sendChat("id/one", "  学习 Python  ", "2026-12-08", controller.signal);
  const [url, request] = fetchMock.mock.calls[0];
  expect(url).toBe("/api/conversations/id%2Fone/runs");
  expect(request.signal).toBe(controller.signal);
  const body = JSON.parse(request.body);
  expect(Object.keys(body).sort()).toEqual(["message", "planning"]);
  expect(body.message).toBe("学习 Python");
  expect(body.planning.window.start_at).toBe("2026-12-08T00:00:00+08:00");
});
