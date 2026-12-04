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
| `app/` | 页面、布局、Metadata、工作台会话检查与 BFF Route Handler。工作台跨业务交互在私有 `_components` 中组合。 |
| `features/` | 按任务、日历、认证、小谱及公开页面组织组件、请求、类型和局部状态。 |
| `components/ui/`、`hooks/`、`providers/`、`types/` | 跨业务 UI、Hooks、主题和契约类型。 |
| `lib/api/client.ts`、`lib/api/errors.ts` | 浏览器到同源 BFF 的 JSON 传输、取消信号与 HTTP 错误。 |
| `lib/api/server/` | Next.js 到 FastAPI 的传输、会话 Cookie、来源检查和响应转发。 |

以编辑任务为例，`features/tasks` 的表单比较初始值和当前值，把变更字段交给 `editTask`。后者通过浏览器传输层调用 `PATCH /api/tasks/:taskId/edit`。清空可选时间时提交 `null`，没有变化的字段省略。保存成功后，通知任务与日程视图刷新。

运行 `pnpm lint` 可检查模块导入方向。Feature 内组件和 Hook 按业务使用请求函数，Fetch 集中在传输层和服务端供应商适配器。 [前后端架构](../../docs/architecture.md) · [工程规范](../../docs/engineering-standards.md)

## 文件命名

- 源文件使用小写短横线（kebab-case）。例如组件 `task-edit-dialog.tsx`、Hook `use-tasks.ts`、请求模块 `tasks-api.ts` 和样式 `workspace-glass.css`。
- React 组件和类型使用 PascalCase，例如 `TaskEditDialog`。Hook 和普通函数使用 camelCase，例如 `useTasks`。
- Next.js 的 `page.tsx`、`layout.tsx`、`route.ts` 按框架约定命名。路由目录遵循 App Router 约定，例如 `(workspace)`、`_components` 和 `[taskId]`。配置文件和文档沿用各自的惯例。

## 请求路径和认证入口

```text
浏览器中的页面或表单
  → features 下的业务请求
  → lib/api/client.ts
  → app/api 下的同源 BFF
  → lib/api/server/backend-fetch.ts
  → FastAPI
```

登录由 `app/api/auth/login/route.ts` 转发给 FastAPI，返回成功后通过 `lib/api/server/session.ts` 写入 HttpOnly 会话 Cookie。后续业务请求由 `backendFetch` 读取会话并传给后端。

工作台布局在服务端检查当前用户。查询从 `features/auth/server/current-user.ts` 直接调用服务端传输层访问 `/api/v1/auth/me`。未登录或会话过期时，工作台跳转到 `/login`。

BFF 的写请求来源检查和生产访问保护位于 `lib/api/server/bff.ts`。开发时浏览器地址需与 `APP_ORIGIN` 一致，生产模式下 BFF 返回 `503`。

退出登录使用 `POST /api/auth/logout`。BFF 先校验 Origin，再请求 FastAPI 撤销当前会话，随后清除浏览器 Cookie。其他设备的会话继续有效。后端暂时不可用时，界面保留重试入口。所有 BFF 写请求都要求 Origin 匹配 `APP_ORIGIN` 的协议、主机和端口，来源缺失或不匹配返回 403。

## 检查

```sh
pnpm exec next typegen
pnpm exec tsc --noEmit --incremental false
pnpm lint
node --test tests/origin.test.mjs
pnpm build
```

## 公开页面、搜索索引和 AI 搜索

首页 `/` 面向访客介绍个人任务管理和手动排程，已有会话的浏览器会继续进入工作台。`/guide` 提供可直接链接的任务排程问答。两页在服务端输出可见正文、页面标题、描述和 JSON-LD，并共用品牌分享图。公开入口清单位于 `app/_seo/site.ts`。

正式站点构建前，将 `SITE_URL` 设为对外服务的 HTTPS 源地址，例如 `https://planner.example.com`。改域名后重新构建。该值用于 canonical、Open Graph、结构化数据、`/robots.txt` 和 `/sitemap.xml`。开发与预览环境留空时，页面输出 noindex，站点地图为空。BFF 的来源校验继续使用 `APP_ORIGIN`。

登录页及任务、日历工作台使用 noindex，业务 API 使用 X-Robots-Tag 并在 robots.txt 中限制抓取。个人数据的访问控制由现有会话校验负责。`/llms.txt` 提供公开资料链接，AI 搜索也可直接通过首页导航发现指南。[Google AI 搜索说明](https://developers.google.com/search/docs/appearance/ai-features)

上线后，用正式域名检查首页、指南的 canonical 和分享图，核对 `/sitemap.xml` 中的两个地址，然后在已验证的搜索站长平台提交站点地图并查看收录情况。


## 小谱对话

工作台导航和首页的「问小谱」打开 `/chat`。从首页进入时会带上选中的日期。要在本地启用，在前端 `.env.local` 中设置以下变量，模型值使用 OpenAI 项目有权限调用的 Responses API 模型 ID。

```dotenv
OPENAI_API_KEY=你的项目密钥
OPENAI_CHAT_MODEL=你的模型ID
```

重启 `pnpm dev` 后用本地账号登录。浏览器的消息经同源 `/api/chat` 发送，接口验证 Origin 和会话后，从服务端调用 OpenAI Responses API。发送的是聊天内容、最近的对话上下文和选中的日期，任务和日历记录留在工作台。当前会话在页面内保留，刷新后会清除。生产模式沿用已有的 BFF 访问限制。

## 自动化测试与共享组件

执行 `pnpm test` 运行 Vitest 单元测试，执行 `pnpm test:watch` 在开发时持续运行；原有契约与来源校验测试使用 `node --test tests/*.test.mjs`。执行 `pnpm api:check` 验证后端 OpenAPI 和生成类型。跨 Web 应用的基础组件见 [共享组件包](../../packages/ui/README.md)。
