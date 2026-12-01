# DayWeave 架构重构报告

## 改动前审计

- 项目根目录和后端目录没有 Git 元数据。前端独立仓库位于 `main`，已有 9 个修改文件与 5 组未跟踪路径，涉及小谱对话、工作台、主题和配置。重构前保存了后端源码、前端工作树及暂存区差异。
- `PlanningService` 同时承担业务校验、事务和两类资源的数据查询。排程校验在运行时导入 ORM 模型，区间运算和任务硬约束共用一个文件。
- Agent 的协议、运行结果、上下文和错误模块命名不一致。网关层内的手动联调脚本反向导入应用装配入口。Runtime 主链路已经与具体业务服务隔离。
- 同一前端业务的界面、状态、请求和类型分散在 `presentation/` 与 `data-access/`。已有 `features/auth/` 的两个文件为空。工作台页面负责多业务组合，适合放在路由组内。
- 浏览器请求在现有 Fetch 包装中重复序列化与解析调用。服务端 BFF 已经独立处理来源、凭证、超时和取消，应保留其入口和错误语义。
- 移动端现有代码和桌面端共用任务创建 Dialog。独立创建页是已确认的交互方向，当前分支还未实现。

### 基线

| 检查 | 重构前 |
| --- | --- |
| pytest，使用本机 PostgreSQL `dayweave_test` | 546 通过，1 失败。`test_invalid_password_length_returns_422_without_leaking` 发现注册校验错误响应包含原始密码字段输入。 |
| Pyrefly | 1 处 `missing-import`。`tests/api/test_task_edit.py` 的裸导入依赖 pytest 的路径处理。 |
| Python compileall | 通过。 |
| Next 路由类型生成、TypeScript、生产构建 | 通过。Turbopack 提示忽略前端仓库外的用户级 `pnpm-workspace.yaml`。 |
| ESLint | 0 错误、1 警告。`backend-fetch.ts` 的 `catch` 变量未读取。 |
| 前端现有测试 | 3 通过。Node 对现有 TS 测试依赖发出模块类型提示。 |

## 执行前迁移计划

| 原路径 | 目标路径或处理方式 |
| --- | --- |
| `app/api/deps.py`、`app/api/v1/endpoints/*.py` | `app/api/dependencies.py`、`app/api/v1/*.py`，任务路由模块使用 `tasks.py`。 |
| `app/schemas/*_schema.py` | 使用业务名命名；移除无引用的任务创建记录 DTO。公开 DTO 类名继续用于原 OpenAPI 组件。 |
| `app/scheduler/constraints.py`、`tests/scheduler/` | `app/scheduling/{intervals,constraints}.py`、`tests/scheduling/`。校验只依赖所读的值和属性。 |
| `app/agent/{schemas.py,execution_context.py}` | `agent/protocol.py`、`agent/context/execution_context.py`。 |
| `agent/{budget,context,runtime}/error.py`、`agent/gateway/exceptions.py` | 相应模块下 `errors.py`。 |
| `agent/budget/budget_policy.py`、`agent/runtime/schema.py` | `budget/policy.py`、`runtime/models.py`。 |
| `agent/tools/register.py`、`agent/tools/business/get_task.py` | `tools/registry.py`、`tools/handlers/get_task.py`。 |
| `agent/gateway/{openai_compatible.py,smoke.py}` | `gateway/providers/openai_responses.py`、`scripts/llm_smoke.py`。 |
| `PlanningService` 中的资源访问 | 日历事件访问落到 `CalendarEventRepository`，时间块归属查询归入现有 `TaskTimeBlockRepository`。服务继续控制锁、事务和 flush。 |
| `presentation/tasks/`、`data-access/tasks/` | `features/tasks/`，按组件、Hooks、请求、类型和局部辅助函数归位。 |
| `presentation/planning/`、`data-access/planning/` | `features/calendar/`，集中日历事件、日程和已有手动排程界面。 |
| `presentation/assistant/`、`data-access/chat/`、`http/server/openai-chat.ts` | `features/chat/`，保留浏览器接口和服务端供应商边界。 |
| `data-access/auth/`、登录视图、退出按钮 | `features/auth/`，包括业务组件、浏览器 API 和服务端会话查询。 |
| `presentation/views/` 中工作台视图及 `presentation/workspace/` 中工作台组合 | `app/(workspace)/` 各私有 `_components/`，主题上下文移入 `providers/`，日历页面直接组合共享日程组件。 |
| `presentation/public/`、`presentation/components/ui/` | `features/marketing/`、`components/ui/`。 |
| `presentation/{shared,hooks}/`、`data-access/errors.ts`、`http/` | `lib/`、`hooks/`、`lib/api/`；合并重复的 JSON 请求发送逻辑，保留浏览器及后端请求语义。 |

验证以 PostgreSQL 全量测试、前端类型与生产构建为主，同时对比迁移前后的 OpenAPI、ORM 元数据、Next.js 路由和用户工作树文件。已确认但未落地的自动排程、重规划、Agent 写业务及执行恢复见业务规则文档。

## 最终目录与实际迁移

前端和后端的目录树、模块职责与依赖图以当前代码为准。 [架构文档](architecture.md)

- 后端执行了表中的路径迁移。六个 Schema 模块分别命名为 `agenda.py`、`auth.py`、`planning.py`、`scheduling.py`、`task.py` 和 `user.py`。测试模块 `tests/scheduler/ → tests/scheduling/` 保留文件与断言，`tests/api` 成为 Python 包，跨测试的共享辅助函数使用绝对导入。
- 按后续要求明确 Protocol 与实现。原 `agent/gateway/base.py` 迁为 `agent/gateway/protocol.py`，由 Responses 适配器实现。新增 `agent/tools/protocol.py`，`ToolExecutor` 实现 `ToolExecution` 并使用 `ToolLookup`，重命名后的 `ToolRegistry` 实现工具查找。Runtime 构造函数接收 Protocol，原测试替身按结构兼容。
- 任务与日历组件按上述 Feature 归位。两者请求文件进入各自的 `api/`，任务 Hook 和局部工具分别进入 `features/tasks/hooks/` 和 `features/tasks/utils/`。日历 DTO 放在 `features/calendar/types.ts`，跨业务任务状态在 `types/task-status.ts`。
- 登录视图和退出按钮在 `features/auth/components/`，原 `login.ts` 和 `logout.ts` 合并到 `features/auth/api/auth-api.ts`。会话查询和登录解析进 `features/auth/server/`，复用同一份用户响应校验。
- 小谱 UI、浏览器请求与类型分属 `features/chat/components/`、`api/` 与 `types.ts`。原 `chat-availability.ts` 的开关并入 `features/chat/server/openai-chat.ts`，Route Handler 继续执行原认证与请求校验。
- 原 `today-view.tsx`、`tasks-view.tsx` 迁入各路由的 `_components/`。`workspace-shell.tsx`、侧栏、主题设置、工作台日程和任务排程弹窗迁入 `app/(workspace)/_components/`。日历页直接组合相同的日程组件，原薄封装 `calendar-view.tsx` 已合并至入口。
- 原 `http/browser.ts` 迁至 `lib/api/client.ts`，四个 HTTP 动词复用 JSON 发送和解析逻辑。`ApiError` 和原 `data-access/errors.ts` 合并进 `lib/api/errors.ts`，错误提示移到 `lib/api/request-error-message.ts`。原 `presentation/shared/date.ts`、`utils.ts` 分别迁至 `lib/datetime.ts`、`lib/utils.ts`。BFF 和 FastAPI 传输模块留在 `lib/api/server/`，已更新 Origin 测试的导入。
- 移除了无调用方的旧任务创建记录 DTO、幂等服务重复包装方法、日程仓库旧任务状态查询、废弃滚动渐隐 Hook 及空的认证占位文件和导航样式。既有公用 UI 原语以及对应单独 API 路由仍保留。

## 兼容性与回归

FastAPI OpenAPI、ORM 建表及索引 DDL、Alembic 源文件均与基线一致。日历与时间块查询移入 Repository 后，仍沿用原用户范围、Session、查询和 flush 顺序。Agent Gateway、Executor、Budget、工具授权和取消沿用原执行逻辑。前端构建输出的路由与渲染方式一致，7 个有效 CSS 文件逐字节一致。

前端原有未提交修改已通过源码快照核对。原有业务与样式保存在迁移后的路径，原小谱文档配置段完整保留，暂存区未改动。迁移目标文件在工作树中，前端 Git 的普通未暂存差异会将旧路径显示为删除、将新路径显示为未跟踪。

| 检查 | 重构后 |
| --- | --- |
| pytest，真实 PostgreSQL `dayweave_test` | 546 通过、1 既有失败，547 项收集。Agent 及并发幂等覆盖均保留。 |
| Pyrefly、Python compileall | 通过。Pyrefly 0 错误。 |
| 依赖扫描 | Python 顶层和前端本地静态模块未发现循环导入。6 个 ESLint 规则探针拦截了越层导入或直接 Fetch。 |
| Next 类型生成、TypeScript、ESLint、生产构建 | 通过。ESLint 0 错误、0 警告。 |
| 前端现有测试及传输兼容检查 | 3 项 Origin 测试通过。9 组浏览器传输对比覆盖 JSON、HTTP 错误、空响应、网络失败及取消。 |
| 本机 HTTP 联调 | 公开路由、认证后页面渲染、Cookie、写入来源、任务创建与编辑、手动排程、日程聚合、事件写入和退出通过。联调使用测试库，结束后删除本轮记录。生产模式实测首页 200、BFF 503。 |

## 已有问题与结构取舍

- 注册参数无效时，FastAPI 的 422 响应包含原始密码输入，基线测试已有失败。按本次范围单独登记，测试和断言完整保留。
- 当前任务默认 `allow_split=false`，同时移动端沿用任务创建 Dialog。这两处与已确认的 MVP 方向有差异，后续应在独立业务改动中验证默认值与交互。
- 模型实际请求属于供应商联调。本轮使用现有测试替身与关闭模型的本地配置验证系统边界，工作台小谱仍独立于后端 Runtime。
- 自动排程、冲突重规划、执行恢复缺少完整用例和产品参数设计。现有 Service 已能承载单项业务，保留当前模块化单体。引入跨服务用例、时间分配器与执行记录时再设立对应模块。
- 保留实际工程根路径、前端现有顶层目录及后端 `alembic/`。日历和时间块目前共享占用约束及事务策略，继续作为 `PlanningService` 的业务边界。工作台私有组合在路由组中，共享 UI 和主题分别存放在组件与 Provider 目录。
- 环境现有提示包括 Turbopack 忽略仓库外的用户级 pnpm 工作区配置、Node TS 测试模块类型提示、pytest-asyncio 默认事件循环作用域提示。

## 补充重构 · 后端业务编排接口

- 认证与会话、任务及幂等、手动排程、日历和时间块、日程查询统一使用业务 `Protocol`。FastAPI `Depends` 注入接口，Agent 的只读工具使用 `TaskReader`。
- Service 通过构造参数接收 Repository 接口。`app/composition.py` 集中创建具体实现，API 和服务测试使用同一套装配。令牌解析的短事务移入 `AuthService.resolve_user_id`，任务写入和首次幂等结果仍在同一事务。服务直接装配的 Python 调用改为使用 `build_*_service` 工厂。
- 本轮 OpenAPI、ORM DDL 和迁移文件与基线一致。Pyrefly 0 错误，`compileall` 通过。真实 PostgreSQL 回归 546 项通过，仍为同一项注册 422 既有失败。另验证了 HTTP 日程与 Agent 任务查询可注入替代实现并沿用用户身份边界。

### 接口按业务和资源归属

两个原 `protocols.py` 汇总文件拆为 6 个 Service 接口模块和 8 个 Repository 接口模块，共 17 个原 Protocol。调用方从具体的 `*_protocol.py` 导入，构造注入继续由原生产装配模块完成。这次只迁移接口声明和导入路径。以任务为例，业务接口和实现分别为 `protocol/services/task_protocol.py`、`services/task_service.py`，数据访问接口和实现分别为 `protocol/repositories/task_protocol.py`、`repositories/task_repository.py`。文件归属参考了 Spring Boot 的 customer/order 示例以及 Petclinic 各业务包中独立声明的 Repository。 [Spring Boot 目录示例](https://docs.spring.io/spring-boot/reference/using/structuring-your-code.html) · [Petclinic OwnerRepository](https://raw.githubusercontent.com/spring-projects/spring-petclinic/main/src/main/java/org/springframework/samples/petclinic/owner/OwnerRepository.java)

后续新增业务和测试按项目入口及工程规范执行。 [项目 AGENTS.md](../AGENTS.md) · [工程规范](engineering-standards.md) · [MVP 业务规则](business-rules.md)
