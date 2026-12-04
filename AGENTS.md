# DayWeave 工程入口

- 后端位于 `apps/api`，使用 Python 3.14、uv、FastAPI、SQLAlchemy Async、PostgreSQL、Alembic、Pydantic v2 和自研 Agent Runtime。前端项目在 `apps/web`，使用 Next.js App Router、React、TypeScript、Tailwind、shadcn/ui 和 pnpm。修改前分别检查实际项目目录与工作树，保留用户已有修改。
- HTTP 和 Agent Handler 通过业务 `Protocol` 复用 Service。Service 直接使用 Repository；业务 `Protocol` 位于对应 `app/modules/*/application/`。`app/bootstrap/composition.py` 用同一个 Session 装配一次业务操作的依赖，事务由 Service 管理。排程计算只接收所需的值。Runtime 继续依赖模型网关和工具执行接口。
- 前端由 `src/app/` 组合 Feature，Feature 使用共享组件或本业务 API。服务端请求、凭证及供应商访问保留在服务端模块。遵循前端已有的 Next.js 指令和安装版本文档。 [前端 AGENTS.md](apps/web/AGENTS.md)
- 自动排程与固定日程冲突重规划已有实现；Agent 任务写入仅在开发开关启用时开放。执行恢复与移动端独立任务创建页尚未落地。架构任务以源码和测试为准，保持现有公开 API、路由、事务语义及数据库迁移。未经授权禁止新增业务、改变核心业务语义或扩大任务范围。
- 从各项目目录运行检查。后端使用本机独立 `dayweave_test` 库执行 `uv run --locked pytest`，并执行 `uv run --locked pyrefly check app tests scripts` 与 `uv run --locked python -m compileall -q app tests alembic scripts`。前端执行 `pnpm lint`、`pnpm exec next typegen`、`pnpm exec tsc --noEmit --incremental false`、`pnpm test`、`node --test tests/*.test.mjs`、`pnpm api:check` 和 `pnpm build`。 [启动与测试库](README.md)

以这三份文档为准。 [架构](docs/architecture.md) · [业务规则](docs/business-rules.md) · [工程规范](docs/engineering-standards.md)
