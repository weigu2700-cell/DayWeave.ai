# 有谱 DayWeave · Web

有谱的 Next.js 应用。工作台提供任务管理、手动排程和日历。浏览器通过同源 Route Handler 调用 FastAPI。

## 本地开发

运行 FastAPI，并在此目录下的 `.env.local` 配置后端地址和前端来源。以 `http://localhost:3000` 打开工作台时，可以使用以下配置。

```dotenv
FASTAPI_BASE_URL=http://127.0.0.1:8000
APP_ORIGIN=http://localhost:3000
```

```sh
pnpm install
pnpm dev
```

在 `/login` 输入本地账号的邮箱和密码即可进入工作台。数据库迁移和创建测试账号的步骤见 [项目 README](../../README.md)。

## 代码放在哪里

| 目录 | 职责 |
| --- | --- |
| `app/` | Next.js 页面与布局入口、工作台会话检查、`app/api` 下的 BFF Route Handler。 |
| `presentation/` | 页面组合、业务组件、表单与视图状态。页面从数据访问层获取任务、日程及认证数据。 |
| `data-access/` | 按 `tasks`、`planning`、`auth` 组织请求函数与数据类型，负责接口路径、参数和响应转换。 |
| `http/browser.ts` | 浏览器到同源 BFF 的 HTTP 传输，包括 JSON 序列化、响应解析和 HTTP 错误。 |
| `http/server/` | Next.js 到 FastAPI 的 HTTP 传输，负责读取会话 Cookie、发送后端请求，以及 BFF 响应转发。 |

以编辑任务为例，表现层的表单比较初始值和当前值，把变更字段交给数据访问层的 `editTask`。后者选择统一保存接口 `PATCH /api/tasks/:taskId/edit`，由 HTTP 层发送 JSON。清空可选时间时提交 `null`，没有变化的字段省略。保存成功后，表现层通知工作台的任务与日程视图刷新。

运行 `pnpm lint` 会检查层之间的导入方向。表现层的组件和 Hook 调用业务请求函数，`fetch` 集中在 HTTP 层。

## 文件命名

- 源文件使用小写短横线（kebab-case）。例如组件 `task-edit-dialog.tsx`、Hook `use-tasks.ts`、请求模块 `tasks-api.ts` 和样式 `workspace-glass.css`。
- React 组件和类型使用 PascalCase，例如 `TaskEditDialog`。Hook 和普通函数使用 camelCase，例如 `useTasks`。
- Next.js 的 `page.tsx`、`layout.tsx`、`route.ts` 按框架约定命名。路由目录遵循 App Router 约定，例如 `(workspace)`、`_components` 和 `[taskId]`。配置文件和文档沿用各自的惯例。

## 请求路径和认证入口

```text
浏览器中的页面或表单
  → data-access 下的业务请求
  → http/browser.ts
  → app/api 下的同源 BFF
  → http/server/backend-fetch.ts
  → FastAPI
```

登录由 `app/api/auth/login/route.ts` 转发给 FastAPI，返回成功后通过 `http/server/session.ts` 写入 HttpOnly 会话 Cookie。后续业务请求由 `backendFetch` 读取会话并传给后端。

工作台布局在服务端检查当前用户。该查询从 `data-access/auth/current-user.ts` 直接调用服务端传输层访问 `/api/v1/auth/me`。未登录或会话过期时，工作台跳转到 `/login`。

BFF 的写请求来源检查和生产访问保护位于 `http/server/bff.ts`。开发时浏览器地址需与 `APP_ORIGIN` 一致，生产模式下 BFF 返回 `503`。

## 检查

```sh
pnpm exec next typegen
pnpm exec tsc --noEmit --incremental false
pnpm lint
pnpm build
```
