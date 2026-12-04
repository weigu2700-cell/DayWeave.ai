# ARCH-02 架构重构报告

## 范围与迁移映射

| 原位置 | 新位置 |
| --- | --- |
| `backend/day-waeve-server`、`web/day-weave-app` | 重构前已迁至 `apps/api`、`apps/web` |
| `app/main.py`、`app/composition.py`、`app/api/v1/router.py` | `app/main.py` 兼容入口，应用工厂、生命周期、装配与路由移至 `app/bootstrap/` |
| `app/db`、`app/core/rate_limiter.py` | `app/infrastructure/database`、`app/infrastructure/rate_limit` |
| 用户、会话模型、认证服务与路由 | `app/modules/identity` |
| 任务、幂等模型、服务、路由与仓库 | `app/modules/tasks` |
| 日历、时间块、排程、Agenda、任务创建编排 | `app/modules/planning`，纯引擎在 `domain/engine` |
| 会话与消息 ORM 模型 | `app/modules/conversations/infrastructure` |
| Agent HTTP 编排、提示词、业务工具 | `app/modules/assistant`；通用机制保留在 `app/agent` |
| Web 的 `app`、`features` 等目录 | `apps/web/src` 对应目录 |
| Web OpenAPI 快照和生成类型 | `packages/api-client/openapi.json` 和 `src/generated/schema.ts` |

项目树与依赖关系见 [架构](architecture.md)；核心决策与取舍见 [ADR](adr/0001-arch02-modular-monolith.md)。Tasks 和 Planning 仍通过同一 Session 协作；Agent 模型调用不持有业务事务，工具调用使用短 Session。会话模块目前只有模型，没有新增消息 API 或业务流程。

## 验证证据

- 重构前：后端 646 通过、4 跳过；前端 Vitest 9 通过、Node 测试 6 通过；lint、类型检查、构建、后端 Pyrefly 和 compileall 通过。
- 单独 Agent 回归误用开发库配置时，测试夹具按设计阻止执行（344 通过、1 项环境错误）；改用独立测试库重跑后 345 通过。
- 重构后：后端 646 通过、4 跳过（包含 Agent、业务服务、并发、排程和跨用户测试）；前端 Vitest 13 通过、Node 测试 6 通过；lint、类型检查、共享客户端独立类型检查及 Next.js 构建通过。
- 前后 FastAPI OpenAPI JSON 解析后完全相等；`pnpm api:check` 验证快照和生成类型与后端一致。
- 独立 `dayweave_test` 的 Alembic 为 `3b7e2c9d401a (head)`，`alembic check` 无新操作。开发库当前为 `9c4f2a1b8d30`，落后一个 revision，本次没有升级或修改数据库。
- `docker compose config --quiet`、锁文件冻结校验、peer 依赖检查通过；统一启动器启动后，Web `/login` 和 FastAPI `/docs` 返回 200，未认证 `/api/v1/tasks` 返回 401。测试进程已停止。
- 重构前后均有 pytest-asyncio 配置弃用提示；Next.js 构建有外部 pnpm 工作区警告。真实模型联调需显式启用和凭据，4 项原有测试跳过；未将其视为通过。

## 差异、风险和审查重点

- 为避免切换到新 PostgreSQL 卷，Compose 仍保留在 `apps/api/compose.yaml`。当前运行容器来自旧项目 `day-waeve-server`，而在 `apps/api` 默认配置推导项目名为 `api`；新机器或迁移时必须核对项目名及数据库卷，不能直接假设两者相同。
- `packages/ui` 与用户已添加的前端测试保留。没有引入空应用、空 CI、微服务或新基础设施。实际 Conversation 仅有模型，因此没有新增不存在的历史读写逻辑。
- 服务保留现有 DTO 和 ORM 类型，部分跨 Tasks/Planning 模块调用仍是实际业务依赖；未为形式隔离重写事务。共享 API 客户端支持注入传输、认证、路径与查询参数，但响应类型需调用方显式指定。
- 需人工重点审查 Assistant 依赖注入和结果映射、模型注册、业务模块的导入路径、客户端契约和 Next.js BFF。通用 Agent Runtime 的 19 个 Python 文件与基线逐字节一致；数据库历史迁移、业务规则和生产安全限制均未有意修改。
- 重构在 `codex/arch-02-refactor` 上实施。实施前的暂存区包含旧路径删除，提交迁移时应同时纳入新目录，避免只提交删除。

## 启动

确认原数据库及配置后，在仓库根目录运行 `python3 scripts/dev.py`。分别启动可在 `apps/api` 运行 `uv run --locked uvicorn app.main:app --reload --host 127.0.0.1 --port 8000`，在 `apps/web` 运行 `pnpm dev`。
