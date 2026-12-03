# DayWeave 当前架构

DayWeave 采用模块化单体。FastAPI 应用承载业务与模型适配，Next.js 提供 SSR、工作台和同源 BFF，PostgreSQL 保存用户、会话、任务、时间块、事件及任务创建幂等结果。

## 后端目录

```text
backend/day-waeve-server/
├── app/
│   ├── main.py
│   ├── composition.py      按请求或工具调用装配 Service 和 Repository
│   ├── api/
│   │   ├── dependencies.py
│   │   └── v1/
│   │       ├── router.py
│   │       ├── auth.py
│   │       ├── tasks.py
│   │       ├── planning.py
│   │       └── agenda.py
│   ├── agent/
│   │   ├── protocol.py
│   │   ├── budget/           policy.py, errors.py
│   │   ├── context/          execution_context.py, history.py, validator.py, errors.py
│   │   ├── gateway/          protocol.py, errors.py, providers/openai_responses.py
│   │   ├── runtime/          runtime.py, models.py, errors.py
│   │   └── tools/            protocol.py, spec.py, registry.py, executor.py, errors.py, handlers/get_task.py
│   ├── core/                 config, security, rate limiting, idempotency, business errors
│   ├── db/                   base.py, session.py, check.py
│   ├── domain/models/        User, UserSession, Task, TaskTimeBlock, CalendarEvent, TaskCreateRequest
│   ├── protocol/             services/、repositories/，按业务或资源分文件
│   ├── repositories/         数据访问实现
│   ├── scheduling/           intervals.py, constraints.py, models.py, workload.py, availability.py, prioritization.py, allocator.py, planner.py
│   ├── schemas/              auth, user, task, agenda, planning, scheduling
│   └── services/             业务实现
├── alembic/                  env.py, versions/
├── scripts/                  llm_smoke.py
├── tests/                    agent/, api/, core/, scheduling/, services/, conftest.py
├── alembic.ini
├── compose.yaml
├── pyproject.toml
└── uv.lock
```

| 模块 | 职责与边界 |
| --- | --- |
| `main.py` | 注册路由和 Agent 工具，管理模型网关 lifespan。 |
| `composition.py` | 用当前 Session 构造 Repository 和 Service。为 Agent 提供每次调用打开并关闭的只读业务作用域。 |
| `api` | FastAPI 路由、认证依赖与 HTTP 错误映射。`planning` 管理事件及时间块，`agenda` 查询组合后的日程。 |
| `schemas` | Pydantic 请求、响应及业务输入输出。公开 DTO 名称供 OpenAPI 使用。 |
| `services` | 执行具体业务操作。任务、认证、日历写操作和手动排程服务维护各自事务。日程服务组合事件与时间块并映射成响应。 |
| `repositories` | 执行按用户约束的查询、写入与条件更新。占用查询为手动排程和事件、时间块修改共享，日程查询服务于日历展示。 |
| `domain/models`、`db` | 业务实体保留为 ORM Model。`db` 提供 Base、Engine 与 Session Factory，Alembic 从模型包发现元数据。 |
| `scheduling` | `intervals.py` 计算区间和空闲时段。`constraints.py` 选择最早完整可行时段并校验已有时间块。校验只读取所需属性，可直接使用已有模型或普通对象。 |
| `core` | 配置、安全、限流、业务异常和幂等请求哈希。 |

```text
HTTP Router ────────→ 业务 Protocol ← Service 实现
Agent get_task ─────→ TaskReader  ← TaskService
Service ────────────→ 数据访问 Protocol ← Repository 实现 → PostgreSQL
Service ────────────→ Scheduling
composition.py ────→ 组装 Service、Repository 和同一个 AsyncSession

AgentRuntime → LLMGateway (Protocol) ← OpenAICompatibleGateway
      ├─→ ContextHistory / ExecutionContext
      ├─→ BudgetPolicy
      └─→ ToolExecution (Protocol) ← ToolExecutor
                                         └─→ ToolLookup (Protocol) ← ToolRegistry
```

`gateway/protocol.py` 声明模型请求接口，`tools/protocol.py` 声明工具执行与查找接口。Runtime 依赖 `LLMGateway` 和 `ToolExecution`，执行器通过 `ToolLookup` 查找工具并调用 Handler。`agent/protocol.py` 是模型、历史与工具调用的数据协议。

Service 接口按认证、任务、幂等创建、手动排程、日历与时间块、日程查询分文件，并集中在 `app/protocol/services/`。例如 `protocol/services/task_protocol.py` 与 `services/task_service.py` 配对。任务读取接口 `TaskReader` 和继承它的 `TaskOperations` 属于同一业务，留在同一个文件。

Repository 接口按数据资源与查询职责分文件，例如 `protocol/repositories/task_protocol.py` 与 `repositories/task_repository.py`。`api/dependencies.py` 为 HTTP 提供业务接口，Agent 的 `get_task` 直接导入 `TaskReader`。具体对象由 `composition.py` 装配。排程计算使用只读结构类型。

### 事务所有权

- `get_db` 管理 Session 生命周期。`AuthService.resolve_user_id` 完成短读取事务，随后业务 Service 在同一个请求 Session 上开始自己的事务。服务和仓库在装配时共享该 Session。
- `TaskService.create_task_idempotently` 用一个事务完成请求认领、Task 插入与首次结果写入。幂等 Service 和 Repository 沿用同一个 Session。相同键的并发请求通过数据库唯一约束竞争，成功后可重放快照。
- 涉及排程状态的写入沿用用户行锁。任务编辑和时间块失效同事务提交。手动排程、固定日程写入和时间块移动在锁内读取最新占用并执行写入。
- Repository 执行 SQL 或登记 ORM 对象。现有写入口持有 `begin`、`flush` 与异常传播。Agent Handler 通过注入的读取作用域按调用使用短 Session，Run 的模型往返在业务事务外执行。

### Agent 装配和排程扩展

自研 Runtime 已实现 Native Tool Calling、供应商协议双向映射、历史回放、调用与结果对齐、执行预算、Deadline、取消传播与工具授权。FastAPI lifespan 注册了只读 `get_task` 工具。工具参数只接收任务 ID，Handler 使用可信上下文读取当前用户资源。后端 Runtime 尚未接到工作台聊天入口。

当前手动排程使用用户选择的窗口，找到满足硬约束的完整时段后创建一个时间块。纯计算入口 `app.scheduling.planner.plan_schedule` 接收不可变的 `SchedulingInput`，返回候选时间块及逐任务工作量摘要 `SchedulingPlan`。区间计算统一使用 UTC，规划器仅依赖标准库和排程模块。工作台经同源 BFF 调用普通任务创建编排接口。有合法窗口时单独提交自动排程。固定事件可通过后端专用创建入口在事务内重规划。用户可用时间偏好及执行恢复仍待接入。出现真实的多 Service 业务用例时，可引入 `application/` 编排。排程方案计算与事务内应用分开，执行记录待确定身份和恢复语义后再建模。 [业务规则](business-rules.md)

## 前端目录

```text
web/day-weave-app/
├── app/
│   ├── (auth)/login/
│   ├── (public)/             首页、guide 与公开布局
│   ├── (workspace)/
│   │   ├── _components/    工作台 Shell、主题设置和跨 Feature 组合
│   │   ├── home/            页面与专用 _components/
│   │   ├── tasks/           页面与专用 _components/
│   │   ├── calendar/
│   │   └── chat/
│   ├── api/                  auth、tasks、task-blocks、calendar-events、agenda、chat
│   ├── _seo/
│   ├── llms.txt/
│   ├── layout.tsx
│   ├── globals.css
│   ├── robots.ts
│   └── sitemap.ts
├── components/ui/            shadcn 与共享 UI
├── features/
│   ├── auth/                 api/, components/, server/, types.ts
│   ├── calendar/             api/, components/, utils/, types.ts
│   ├── chat/                 api/, components/, server/, types.ts
│   ├── marketing/            首页与指南内容及样式
│   └── tasks/                api/, components/, hooks/, utils/, types.ts
├── hooks/                    Dialog 退出与跨界面刷新
├── lib/
│   ├── api/                  client.ts、errors.ts、request-error-message.ts
│   │   └── server/           backend-fetch.ts、bff.ts、origin.ts、session.ts
│   ├── datetime.ts
│   └── utils.ts
├── providers/                workspace-theme.tsx
├── types/                    task-status.ts
├── public/
├── tests/
├── proxy.ts
├── package.json
└── pnpm-lock.yaml
```

- 路由树负责页面组合、Metadata、SEO 与 BFF。公开页面维持服务端输出，工作台布局在服务端确认会话。交互和主题留在原有 Client Component 边界。
- Feature 维护各自的界面、DTO、请求函数和局部状态。任务与日历的互操作由 `app/(workspace)/_components` 组合。两者共用的任务状态由 `types/task-status.ts` 表达。
- 浏览器用 Feature API 访问同源 `/api/*`，由 `lib/api/client.ts` 处理 JSON 与 HTTP 错误。Route Handler 通过 `lib/api/server/backend-fetch.ts` 调用 FastAPI，认证从 HttpOnly 会话读取。服务端布局直接查询后端当前用户。
- 当前 `/api/chat` 是开发模式下的 Agent 入口。Next.js 校验来源和会话后，由 `lib/api/server/bff.ts` 透传到 FastAPI `/api/v1/agent/run`；开关在 `features/chat/server/chat-access.ts`，请求与响应类型来自 OpenAPI 生成的 `types/api`。

## 配置与运行

后端使用本项目绝对路径下的 `.env`，主要配置为 `DATABASE_URL`、Compose 的 `POSTGRES_*`、认证的 `SESSION_TTL_SECONDS`、`LOGIN_RATE_LIMIT_*`，以及可选的 `DASHSCOPE_API_KEY`、`DASHSCOPE_BASE_URL`、`LLM_MODEL`、`LLM_TIMEOUT`。启用后端网关时需同时提供模型供应商密钥和地址。

前端用 `.env.local` 提供 `FASTAPI_BASE_URL`、`APP_ORIGIN`、可选的 `SITE_URL` 和聊天配置 `OPENAI_API_KEY`、`OPENAI_CHAT_MODEL`。只有服务端读取会话和密钥。生产构建可执行，现有 BFF 开发模式限制仍生效。 [本地启动](../README.md) · [前端配置](../web/day-weave-app/README.md)
