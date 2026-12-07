import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import ChatView from "@/features/chat/components/chat-view";
import { ApiError } from "@/lib/api/errors";
import type { ChatMessage } from "@/features/chat/types";

const api = vi.hoisted(() => ({
  listConversations: vi.fn(),
  createConversation: vi.fn(),
  listMessages: vi.fn(),
  sendChat: vi.fn(),
}));
vi.mock("@/features/chat/api/chat-api", () => api);

function conversation(id: string) {
  return {
    id,
    title: `会话 ${id}`,
    user_id: "user",
    created_at: "2026-12-07T00:00:00Z",
    updated_at: "2026-12-07T00:00:00Z",
  };
}

function message(
  id: string,
  sequence: number,
  role: "user" | "assistant",
  content: string | null,
  extra: Partial<ChatMessage> = {},
): ChatMessage {
  return {
    id,
    sequence,
    role,
    content,
    conversation_id: "c",
    run_id: "run",
    run_status: role === "assistant" ? "completed" : null,
    stop_reason: null,
    business_state: null,
    business_result: null,
    created_at: "2026-12-07T00:00:00Z",
    updated_at: "2026-12-07T00:00:00Z",
    ...extra,
  };
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

beforeEach(() => {
  vi.resetAllMocks();
  sessionStorage.clear();
  window.history.replaceState(null, "", "/chat?date=2026-12-08");
  Element.prototype.scrollIntoView = vi.fn();
  api.listConversations.mockResolvedValue([]);
  api.listMessages.mockResolvedValue([]);
});

it("首次发送才创建会话，后续只发送当前输入并使用服务端历史", async () => {
  const user = userEvent.setup();
  api.createConversation.mockResolvedValue(conversation("new-1"));
  api.sendChat.mockResolvedValue({});
  api.listMessages.mockImplementation(async () =>
    api.sendChat.mock.calls.length
      ? [message("u1", 1, "user", "第一句"), message("a1", 2, "assistant", "第一条回复")]
      : [],
  );
  render(<ChatView enabled date="2026-12-08" />);
  expect(api.createConversation).not.toHaveBeenCalled();
  await user.type(screen.getByLabelText("发消息给小谱"), "第一句");
  await user.click(screen.getByRole("button", { name: "发送消息" }));
  expect(await screen.findByText("第一条回复")).toBeInTheDocument();
  expect(window.location.search).toContain("date=2026-12-08");
  expect(window.location.search).toContain("conversation=new-1");
  expect(api.sendChat.mock.calls[0].slice(0, 3)).toEqual(["new-1", "第一句", "2026-12-08"]);
  await user.type(screen.getByLabelText("发消息给小谱"), "第二句");
  await user.click(screen.getByRole("button", { name: "发送消息" }));
  await waitFor(() => expect(api.sendChat).toHaveBeenCalledTimes(2));
  expect(api.createConversation).toHaveBeenCalledTimes(1);
  expect(api.sendChat.mock.calls[1][1]).toBe("第二句");
});

it("从 URL 恢复会话，展示运行失败但业务已创建及排程未知", async () => {
  window.history.replaceState(null, "", "/chat?conversation=restore");
  api.listMessages.mockResolvedValue([
    message("a", 2, "assistant", null, {
      run_status: "failed",
      business_state: "reported",
      business_result: {
        creations: [
          { title: "读书", state: "created", task_id: "t" },
          { title: "运动", state: "failed" },
        ],
        scheduling: { state: "unknown" },
      },
    }),
  ]);
  render(<ChatView enabled compact />);
  expect(await screen.findByText("运行失败")).toBeInTheDocument();
  expect(screen.getByText("读书：已创建")).toBeInTheDocument();
  expect(screen.getByText("运动：创建失败")).toBeInTheDocument();
  expect(screen.getByText("排程结果待确认")).toBeInTheDocument();
});

it("切换会话时忽略旧请求的迟到响应", async () => {
  const user = userEvent.setup();
  const old = deferred<ChatMessage[]>();
  window.history.replaceState(null, "", "/chat?conversation=old");
  api.listConversations.mockResolvedValue([conversation("old"), conversation("new")]);
  api.listMessages.mockImplementation((id: string) =>
    id === "old" ? old.promise : Promise.resolve([message("new-message", 1, "user", "新会话内容")]),
  );
  render(<ChatView enabled />);
  await screen.findByRole("option", { name: /会话 new/ });
  await user.selectOptions(screen.getByLabelText("历史会话"), "new");
  expect(await screen.findByText("新会话内容")).toBeInTheDocument();
  old.resolve([message("old-message", 1, "user", "旧会话内容")]);
  await waitFor(() => expect(screen.queryByText("旧会话内容")).not.toBeInTheDocument());
});

it("网络异常后只能同步，不会自动重发；pending 结束后恢复发送", async () => {
  const user = userEvent.setup();
  window.history.replaceState(null, "", "/chat?conversation=uncertain");
  api.sendChat.mockRejectedValue(new TypeError("network"));
  api.listMessages
    .mockResolvedValueOnce([])
    .mockResolvedValueOnce([
      message("u", 1, "user", "安排"),
      message("a", 2, "assistant", null, { run_status: "pending" }),
    ])
    .mockResolvedValueOnce([message("u", 1, "user", "安排"), message("a", 2, "assistant", "完成")]);
  render(<ChatView enabled />);
  await waitFor(() => expect(api.listMessages).toHaveBeenCalled());
  await user.type(screen.getByLabelText("发消息给小谱"), "安排");
  await user.click(screen.getByRole("button", { name: "发送消息" }));
  expect(await screen.findByText(/结果暂时无法确认/)).toBeInTheDocument();
  await user.type(screen.getByLabelText("发消息给小谱"), "下一条");
  expect(screen.getByRole("button", { name: "发送消息" })).toBeDisabled();
  await user.click(screen.getByRole("button", { name: "同步消息" }));
  expect(await screen.findByText("正在处理")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "发送消息" })).toBeDisabled();
  await user.click(screen.getByRole("button", { name: "同步消息" }));
  expect(await screen.findByText("完成")).toBeInTheDocument();
  await waitFor(() => expect(screen.getByRole("button", { name: "发送消息" })).toBeEnabled());
  expect(api.sendChat).toHaveBeenCalledTimes(1);
});

it("停止等待不当作服务端撤销，409 后也只能同步", async () => {
  const user = userEvent.setup();
  window.history.replaceState(null, "", "/chat?conversation=stop");
  api.sendChat.mockImplementation(
    (_id: string, _text: string, _date: string, signal: AbortSignal) =>
      new Promise((_resolve, reject) =>
        signal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError"))),
      ),
  );
  render(<ChatView enabled />);
  await waitFor(() => expect(api.listMessages).toHaveBeenCalled());
  await user.type(screen.getByLabelText("发消息给小谱"), "安排");
  await user.click(screen.getByRole("button", { name: "发送消息" }));
  await user.click(screen.getByRole("button", { name: "停止回复" }));
  expect(await screen.findByText(/已停止等待，服务端可能仍在处理/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "同步消息" })).toBeInTheDocument();
  expect(api.sendChat).toHaveBeenCalledTimes(1);
});

it("409 冲突提示同步并阻止再次提交", async () => {
  const user = userEvent.setup();
  window.history.replaceState(null, "", "/chat?conversation=busy");
  api.sendChat.mockRejectedValue(new ApiError(409, "会话忙"));
  render(<ChatView enabled />);
  await waitFor(() => expect(api.listMessages).toHaveBeenCalled());
  fireEvent.change(screen.getByLabelText("发消息给小谱"), { target: { value: "安排" } });
  await user.click(screen.getByRole("button", { name: "发送消息" }));
  expect(await screen.findByText(/该会话已有运行/)).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("发消息给小谱"), { target: { value: "下一条" } });
  expect(screen.getByRole("button", { name: "发送消息" })).toBeDisabled();
  expect(api.sendChat).toHaveBeenCalledTimes(1);
});

it("历史同步失败时禁止发送，恢复同步后才可继续", async () => {
  const user = userEvent.setup();
  window.history.replaceState(null, "", "/chat?conversation=sync-error");
  api.listMessages.mockRejectedValueOnce(new TypeError("offline")).mockResolvedValueOnce([]);
  render(<ChatView enabled />);
  expect(await screen.findByText(/同步失败/)).toBeInTheDocument();
  await user.type(screen.getByLabelText("发消息给小谱"), "安排");
  expect(screen.getByRole("button", { name: "发送消息" })).toBeDisabled();
  await user.click(screen.getByRole("button", { name: "同步消息" }));
  await waitFor(() => expect(screen.getByRole("button", { name: "发送消息" })).toBeEnabled());
});

it("刷新后保留未知请求保护，直到服务端出现终态", async () => {
  const user = userEvent.setup();
  window.history.replaceState(null, "", "/chat?conversation=reload-guard");
  sessionStorage.setItem("dayweave:chat:pending:reload-guard", JSON.stringify({ before: 2 }));
  api.listMessages
    .mockResolvedValueOnce([message("old-u", 1, "user", "旧问题"), message("old-a", 2, "assistant", "旧回复")])
    .mockResolvedValueOnce([
      message("new-u", 3, "user", "新问题"),
      message("new-a", 4, "assistant", "已结束", { run_status: "stopped" }),
    ]);
  render(<ChatView enabled />);
  expect(await screen.findByText(/结果尚未确认/)).toBeInTheDocument();
  await user.type(screen.getByLabelText("发消息给小谱"), "下一条");
  expect(screen.getByRole("button", { name: "发送消息" })).toBeDisabled();
  await user.click(screen.getByRole("button", { name: "同步消息" }));
  expect(await screen.findByText("已结束")).toBeInTheDocument();
  expect(screen.getByText("运行中止")).toBeInTheDocument();
  await waitFor(() => expect(screen.getByRole("button", { name: "发送消息" })).toBeEnabled());
});

it("未知业务状态不会根据任务数量宣称创建或排程成功", async () => {
  window.history.replaceState(null, "", "/chat?conversation=unknown-result");
  api.listMessages.mockResolvedValue([message("unknown-a", 2, "assistant", null, {
    run_status: "stopped", business_state: "unknown",
    business_result: { creations: [{ title: "写作", state: "unknown" }], scheduling: { state: "not_attempted" } },
  })]);
  render(<ChatView enabled />);
  expect(await screen.findByText(/业务结果待确认/)).toBeInTheDocument();
  expect(screen.getByText("写作：结果待确认")).toBeInTheDocument();
  expect(screen.getByText("未尝试排程")).toBeInTheDocument();
  expect(screen.queryByText(/已创建并安排/)).not.toBeInTheDocument();
});

it("运行期间切换会话后，旧运行结果不会覆盖新会话", async () => {
  const user = userEvent.setup();
  const run = deferred<unknown>();
  window.history.replaceState(null, "", "/chat?conversation=run-old");
  api.listConversations.mockResolvedValue([conversation("run-old"), conversation("run-new")]);
  api.listMessages.mockImplementation(async (id: string) => id === "run-new" ? [message("new-msg", 1, "user", "另一个会话")] : []);
  api.sendChat.mockReturnValue(run.promise);
  render(<ChatView enabled />);
  await screen.findByRole("option", { name: /会话 run-new/ });
  await waitFor(() => expect(api.listMessages).toHaveBeenCalled());
  await user.type(screen.getByLabelText("发消息给小谱"), "旧会话消息");
  await user.click(screen.getByRole("button", { name: "发送消息" }));
  await user.selectOptions(screen.getByLabelText("历史会话"), "run-new");
  expect(await screen.findByText("另一个会话")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "停止回复" })).not.toBeInTheDocument();
  run.resolve({ status: "completed", text: "不应直接显示" });
  await waitFor(() => expect(screen.queryByText("另一个会话仍在等待响应。")).not.toBeInTheDocument());
  expect(screen.queryByText("不应直接显示")).not.toBeInTheDocument();
  expect(screen.getByText("另一个会话")).toBeInTheDocument();
});

it("创建会话期间发生导航时不会向旧意图自动发送", async () => {
  const user = userEvent.setup();
  const creating = deferred<ReturnType<typeof conversation>>();
  api.createConversation.mockReturnValue(creating.promise);
  render(<ChatView enabled />);
  await user.type(screen.getByLabelText("发消息给小谱"), "写一篇文章");
  await user.click(screen.getByRole("button", { name: "发送消息" }));
  expect(screen.getByRole("button", { name: "新对话" })).toBeDisabled();
  window.dispatchEvent(new PopStateEvent("popstate"));
  creating.resolve(conversation("orphan-after-navigation"));
  await waitFor(() => expect(screen.getByRole("button", { name: "新对话" })).toBeEnabled());
  expect(api.sendChat).not.toHaveBeenCalled();
  expect(window.location.search).not.toContain("conversation=");
});

it("仅将助手消息渲染为 Markdown，用户消息保持原文", async () => {
  window.history.replaceState(null, "", "/chat?conversation=markdown-view");
  api.listMessages.mockResolvedValue([
    message("markdown-user", 1, "user", "**用户原文**"),
    message("markdown-assistant", 2, "assistant", "## 今日建议\n\n- **先休息**"),
  ]);
  render(<ChatView enabled compact />);
  expect(await screen.findByRole("heading", { name: "今日建议" })).toBeInTheDocument();
  expect(screen.getByText("先休息").tagName).toBe("STRONG");
  expect(screen.getByText("**用户原文**").tagName).toBe("P");
});
