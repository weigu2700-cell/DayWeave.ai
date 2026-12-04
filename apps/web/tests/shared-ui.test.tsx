import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { Button } from "@dayweave/ui/button";
import { Input } from "@dayweave/ui/input";

it("共享按钮处理点击并遵守禁用状态", async () => {
  const user = userEvent.setup();
  const click = vi.fn();
  const { rerender } = render(<Button onClick={click}>保存</Button>);
  await user.click(screen.getByRole("button", { name: "保存" }));
  expect(click).toHaveBeenCalledOnce();
  rerender(<Button disabled onClick={click}>保存</Button>);
  await user.click(screen.getByRole("button", { name: "保存" }));
  expect(click).toHaveBeenCalledOnce();
});

it("共享输入框支持标签和输入", async () => {
  const user = userEvent.setup();
  render(<label>标题<Input /></label>);
  await user.type(screen.getByRole("textbox", { name: "标题" }), "写计划");
  expect(screen.getByRole("textbox", { name: "标题" })).toHaveValue("写计划");
});
