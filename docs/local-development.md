# 本地开发指南

本仓库是 monorepo：后端在 `apps/api`（Python 3.14、uv、FastAPI、SQLAlchemy Async、PostgreSQL、Alembic），前端在 `apps/web`（Next.js App Router、React、TypeScript、Tailwind、pnpm），共享 React Web 组件在 `packages/ui`，pnpm 工作区及锁文件位于仓库根目录。所有命令都在对应项目目录执行。

## 准备

- Python 3.14 与 `uv`
- Docker Compose
- Node.js 24 与前端 `package.json` 指定的 pnpm 版本
- Git

## 1. 配置环境变量

后端：

```sh
cd apps/api
cp .env.example .env
```

编辑 `.env`，填入本地 PostgreSQL 的账号、密码和 `DATABASE_URL`。示例值只是占位符，真实 `.env` 已被 Git 忽略，不要提交。模型网关是可选的：保持 `DASHSCOPE_API_KEY` 与 `DASHSCOPE_BASE_URL` 都不设置即可关闭 Agent 网关；启用时必须同时设置两者。

前端：

```sh
cd apps/web
cp .env.example .env.local
```

`FASTAPI_BASE_URL` 指向后端（默认 `http://127.0.0.1:8000`），`APP_ORIGIN` 必须与浏览器地址的协议、主机和端口一致（默认 `http://localhost:3000`）。`SITE_URL` 仅用于已部署的公开站点，必须是 HTTPS origin；留空时公开页面不会被索引。`OPENAI_API_KEY` 与 `OPENAI_CHAT_MODEL` 仅用于开发模式的小谱文本聊天。

## 2. 统一启动开发服务

完成环境配置、启动数据库并执行迁移后，在仓库根目录运行 `python3 scripts/dev.py`。该命令同时启动 FastAPI 和 Next.js；按 Ctrl+C 停止两者。需要预先安装 Python、uv 和 pnpm，数据库需单独启动。服务退出时，启动器会停止另一个进程。

以下命令也可用于分别启动和排查。

## 2.1 启动数据库和后端

```sh
cd apps/api
docker compose up -d db
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

FastAPI 的本地 API 文档在 `http://127.0.0.1:8000/docs`。

## 3. 启动前端

```sh
cd apps/web
pnpm install
pnpm dev
```

打开 `http://localhost:3000/home`。首次使用先在 FastAPI API 文档调用 `POST /api/v1/auth/register` 创建本地账号，再到 `/login` 登录。

## 4. 测试

后端集成测试使用独立的 `dayweave_test` 库。首次运行前创建并迁移：

```sh
cd apps/api
docker compose exec -T db sh -c 'createdb -U "$POSTGRES_USER" dayweave_test'
(
  export DATABASE_URL='postgresql+asyncpg://YOUR_USER:YOUR_PASSWORD@127.0.0.1:5433/dayweave_test'
  uv run --locked alembic upgrade head && uv run --locked pytest
)
uv run --locked pyrefly check app tests scripts
uv run --locked python -m compileall -q app tests alembic scripts
```

将 `YOUR_USER` / `YOUR_PASSWORD` 换成 `.env` 中的实际值，库名保持 `dayweave_test`。

前端：

```sh
cd apps/web
pnpm lint
pnpm exec next typegen
pnpm exec tsc --noEmit --incremental false
pnpm test
node --test tests/*.test.mjs
pnpm api:check
pnpm build
```

## 5. 已知提示

- 生产模式下 Next.js BFF 的写入保护返回 `503`，本地联调使用 `pnpm dev`。
- 小谱只在 `NODE_ENV=development` 且配置了模型时可用，且与后端 Agent Runtime 不相连。
- 自动排程和冲突重规划已有后端用例。工作台接入、执行恢复和 Agent 业务写入仍待实现，详见 `docs/business-rules.md`。
- 校验错误不会回显密码或令牌等敏感字段，实现位于 `app/api/validation_errors.py`。

## 6. 深入阅读

[项目入口](../AGENTS.md) · [架构](architecture.md) · [业务规则](business-rules.md) · [工程规范](engineering-standards.md) · [Agent 指南](agent-guide.md)

共享 API 契约位于 `packages/api-client`，后端接口变更后从 `apps/web` 执行 `pnpm api:sync`；`pnpm api:check` 在临时目录重新生成并逐字节对比，不依赖暂存状态。
