# DayWeave 工程规范

## 模块与导入

- 按现有业务职责组织代码。HTTP 和 Agent Handler 从对应业务的 对应 `modules/*/application/*_protocol.py` 导入接口。简单查询和 CRUD 由已有 Service 实现，跨服务编排出现后再引入共用的用例入口。
- Service 通过构造参数接收按资源定义的具体 Repository。`app/bootstrap/composition.py` 提供生产装配，同一业务事务的 Service 和 Repository 共用同一个 Session。测试可复用这些工厂，或在需要单独验证编排时注入符合契约的替代实现。
- 业务接口文件用业务或资源前缀命名，放在所属模块的 `application/`。一个文件可以维护同一能力的相关接口，例如任务读写接口与其只读子集。调用方直接导入具体接口文件。
- 后端使用 `app.*` 绝对导入。避免通配符、循环重导出和动态导入。包入口只维护必要的公共符号，保留 Alembic 模型注册。移动文件时一起更新实际入口、测试导入和 Mock Patch Path。
- 前端由 `app/` 组合业务。单 Feature 使用的组件、Hook、请求、类型和工具留在该 Feature。Feature 通过路由组合跨业务行为。真正共享的 UI、类型、Hooks、传输逻辑和 Provider 使用对应的顶层目录。
- 声明框架入口时按 App Router 约定组织。`page.tsx` 和 `layout.tsx` 负责组合和 Metadata，较大的专用视图放路由私有目录。组件默认在服务端，交互状态、浏览器 API 和事件处理使用尽可能小的 Client Component 边界。
- 前端采用具名模块导出，现有组件和 Next.js 入口可按其惯例保留默认导出。类型用 `import type` 或内联 `type`。跨目录引用优先 `@/`，局部模块可用相对导入。跨 Web 应用复用的基础组件放在 `packages/ui`，Web 专用组件留在 `apps/web/src/components/ui`；共享包不依赖 Feature 或应用模块，宿主提供主题变量。

## 命名

| 对象 | 规范 |
| --- | --- |
| Python 目录、文件、函数和方法 | `snake_case`，例如 `scheduling`、`create_task`。内部成员加下划线前缀。 |
| Python 类、异常和常量 | `PascalCase`，异常以 `Error` 结尾，常量用 `UPPER_SNAKE_CASE`。Repository 和 Service 使用职责后缀。 |
| Python Schemas | 创建、更新、响应分别优先用 `TaskCreate`、`TaskUpdate`、`TaskResponse`。公开 DTO 改名需评估 OpenAPI 兼容性。 |
| Python 测试 | `test_*.py`、`test_*`，按主要测试范围组织。 |
| TS/TSX 目录与文件 | `kebab-case`，Hook 文件用 `use-*.ts`。路由分组、动态参数、配置文件按框架约定。 |
| TS 类型与 React 组件 | `PascalCase`，Props 使用组件名加 `Props`，Interface 无 `I` 前缀。 |
| TS 函数、变量和常量 | `camelCase`，Hook 以 `use` 开头。模块级固定策略常量用 `UPPER_SNAKE_CASE`。 |
| CSS 与前端测试 | 自定义类名、变量名用 `kebab-case`。测试文件用 `*.test.ts`、`*.test.tsx` 或当前 Node runner 可执行的 `*.test.mjs`。 |
| 数据库 | 新表用复数 `snake_case`，列用 `snake_case`。约束和索引用类型、表和关键字段命名，例如 `uq_task_create_request_user_key`。已落地的表结构和迁移历史保持兼容。 |

文件名表达业务含义。已在 `schemas/` 中的模块用 `task.py`，已在 `agent/tools/` 中的模块用 `registry.py`，Service 和 Repository 文件保留职责后缀。用 `claim_or_replay` 等名称表达行为。少量共同逻辑可复用时先评估现有模块和代码，避免空目录、无调用的接口与通用工具堆积。

## API 与请求

- Python 和 API JSON 使用 `snake_case`。UUID 按字符串传输，日期时间使用带时区的 ISO 8601，工作量使用整数分钟。前端本地状态用 `camelCase`，DTO 保留传输字段。需要域模型时通过明确的 Mapper 转换。
- 部分更新区分字段缺省与 `null`。前者保留原值，后者仅用于契约允许清空的字段。状态枚举对照后端校验和持久化约束。
- 浏览器用 Feature API 调用同源 BFF。Fetch 的 JSON、状态解析与取消传递位于 `lib/api/client.ts`，调用者可按现有接口传入 `AbortSignal`。服务端 `backendFetch` 负责 URL、凭证与默认超时，组合来访取消并保留错误语义。调用供应商的请求位于对应服务端适配器。
- HTTP 失败、确定的业务失败及写入结果未知分别处理。超时、取消、连接异常后先确认原写入结果，界面只汇报已经确认成功的事实。修改公开接口需核对路径、方法、字段、状态码、响应头和客户端兼容。

## Session、安全与验证

- 一个原子写入用例使用同一 `AsyncSession`，事务由业务入口管理。Repository 可查询、持久化及获取所需行锁，提交和回滚属于事务所有者。保持同一用例内的锁与查询顺序，测试异常路径及竞争结果。
- 认证用户来自服务器会话或可信 `ExecutionContext`。请求体、模型参数和工具输出禁止覆盖该身份。查询和写入一律在用户范围内执行。
- Cookie 保留 HttpOnly、SameSite 及适用的 Secure 属性。写请求按配置核对 Origin，后端凭证只发给校验过的服务端地址。令牌、密钥、密码和敏感配置禁止进入客户端、日志、请求错误和提交历史。
- 后端覆盖业务规则、API/工具边界、事务回滚与跨用户隔离。并发及幂等验证保留真实 PostgreSQL。前端可将单元测试与组件共置，跨页面联调集中在 `tests/`。保留现有断言，记录既有失败、验证环境和未运行检查。
- 后端启动模块为 `app.main:app`，模型网关联调入口为 `python -m scripts.llm_smoke`。网关联调会发起真实模型请求，需要既有的服务端模型配置。 [运行和回归命令](../AGENTS.md) · [本地配置](../README.md)
