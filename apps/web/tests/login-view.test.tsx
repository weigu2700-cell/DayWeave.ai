import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import LoginView from "@/features/auth/components/login-view";
import { ApiError } from "@/lib/api/errors";

const mocks = vi.hoisted(() => ({ login: vi.fn(), replace: vi.fn(), refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace: mocks.replace, refresh: mocks.refresh }) }));
vi.mock("@/features/auth/api/auth-api", () => ({ login: mocks.login }));

beforeEach(() => vi.resetAllMocks());

it("登录成功后进入工作台", async () => {
  const user = userEvent.setup();
  mocks.login.mockResolvedValue(undefined);
  render(<LoginView />);
  await user.type(screen.getByLabelText("邮箱"), "user@example.com");
  await user.type(screen.getByLabelText("密码"), "password123");
  await user.click(screen.getByRole("button", { name: "登录" }));
  expect(mocks.login).toHaveBeenCalledWith("user@example.com", "password123");
  expect(mocks.replace).toHaveBeenCalledWith("/home");
  expect(mocks.refresh).toHaveBeenCalledOnce();
});

it("登录失败显示后端错误，并允许重试", async () => {
  const user = userEvent.setup();
  mocks.login.mockRejectedValue(new ApiError(401, "邮箱或密码错误"));
  render(<LoginView />);
  await user.type(screen.getByLabelText("邮箱"), "user@example.com");
  await user.type(screen.getByLabelText("密码"), "wrongpass");
  await user.click(screen.getByRole("button", { name: "登录" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("邮箱或密码错误");
  expect(screen.getByRole("button", { name: "登录" })).toBeEnabled();
  expect(mocks.replace).not.toHaveBeenCalled();
});
