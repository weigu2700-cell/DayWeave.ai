import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { ChatMarkdown } from "@/features/chat/components/chat-markdown";

it("正确渲染标题、列表、强调、表格与任务清单", () => {
  render(<ChatMarkdown content={'## 计划\n\n- **阅读**\n- ~~跳过~~\n\n| 项目 | 分钟 |\n| --- | --- |\n| 学习 | 30 |\n\n- [x] 完成'} />);
  expect(screen.getByRole("heading", { name: "计划" })).toBeInTheDocument();
  expect(screen.getByText("阅读").tagName).toBe("STRONG");
  expect(screen.getByText("跳过").tagName).toBe("DEL");
  const table = screen.getByRole("region", { name: "可横向滚动的表格" });
  expect(within(table).getByRole("columnheader", { name: "项目" })).toBeInTheDocument();
  expect(within(table).getByRole("cell", { name: "学习" })).toBeInTheDocument();
  expect(screen.getByRole("checkbox")).toBeChecked();
  expect(screen.getByRole("checkbox")).toBeDisabled();
});

it("代码块可复制，复制失败时提供可见提示", async () => {
  const user = userEvent.setup();
  const writeText = vi.fn().mockResolvedValue(undefined);
  Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } });
  render(<ChatMarkdown content={'```python\nprint("你好")\n```'} />);
  await user.click(screen.getByRole("button", { name: "复制代码" }));
  expect(writeText).toHaveBeenCalledWith('print("你好")\n');
  expect(screen.getByText("已复制")).toBeInTheDocument();
  writeText.mockRejectedValueOnce(new Error("unavailable"));
  await user.click(screen.getByRole("button", { name: "复制代码" }));
  expect(await screen.findByRole("status")).toHaveTextContent("复制不可用");
});

it("不执行 HTML、危险链接或自动加载远程图片", () => {
  const { container } = render(<ChatMarkdown content={'<script>alert(1)</script>\n\n[坏链接](javascript:alert(1))\n\n[安全链接](https://example.com)\n\n![示意图](https://example.com/image.png)'} />);
  expect(container.querySelector("script")).toBeNull();
  expect(container.querySelector("img")).toBeNull();
  expect(screen.getByText("坏链接")).not.toHaveAttribute("href", expect.stringContaining("javascript:"));
  expect(screen.getByRole("link", { name: "安全链接" })).toHaveAttribute("rel", "noopener noreferrer");
  expect(screen.getByRole("link", { name: "打开图片" })).toHaveAttribute("href", "https://example.com/image.png");
});
