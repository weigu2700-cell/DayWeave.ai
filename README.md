# 有谱 DayWeave.ai

有谱是一款面向个人事务与时间管理的应用。当前版本可以记录个人待办、手动安排任务和管理日历事件。工作台提供开发模式下的小谱文本聊天。

Personal AI task and calendar agent with a custom tool-calling runtime. Task management and manual scheduling today; automatic scheduling and recovery on the roadmap.

完整的本地启动步骤、环境变量和测试命令见 [本地开发指南](docs/local-development.md)。

## 当前功能

| 页面 | 可以做什么 |
| --- | --- |
| `/home` 我的一天 | 查看当日安排、快速记录待办、为待安排任务选择时间窗口。 |
| `/tasks` 全部任务 | 搜索、筛选、排序，统一保存任务信息和时间约束，更新状态，查看或取消排程。 |
| `/calendar` 日历 | 切换日视图和周视图，创建、编辑和删除事件，查看或调整任务时间块。 |
| `/chat` 小谱 | 在配置模型的本地开发环境中对话，获取任务整理与时间规划建议。 |

手动排程会在用户选定的窗口内查找满足任务约束且无冲突的时段。修改硬约束可能取消失效的排程，任务可回到待安排列表，由用户重新选择时间。

## 项目结构

| 目录 | 职责 |
| --- | --- |
| [web/day-weave-app](web/day-weave-app/) | Next.js、React、TypeScript 和 Tailwind CSS。App Router 提供路由及 BFF，任务、日历、认证和小谱按 Feature 组织。 |
| [backend/day-waeve-server](backend/day-waeve-server/) | FastAPI、SQLAlchemy Async、PostgreSQL 和 Alembic。包含 API、业务服务、数据模型、迁移和测试。 |

浏览器访问 Next.js 的同源 `/api/*`，由 BFF 使用 `backendFetch` 调用 FastAPI 的 `/api/v1/*`。FastAPI 根据会话识别用户，业务查询和写入按用户隔离。 [架构](docs/architecture.md) · [业务规则](docs/business-rules.md) · [工程规范](docs/engineering-standards.md)

后端多词文件名使用小写下划线（`snake_case`），例如 `task_service.py` 和 `test_task_status.py`。Docker Compose 配置使用 `compose.yaml`，可在后端目录直接运行 `docker compose`。

## 本地启动

准备 Python 3.14、`uv`、Docker Compose、Node.js 24 和前端 `package.json` 指定的 pnpm 版本。

### 1. 启动数据库和 FastAPI

从项目根目录进入 `backend/day-waeve-server`，把 `.env.example` 复制为 `.env` 并填写本地数据库账号、密码和连接串。示例文件中的值只是占位符；真实 `.env` 已被 Git 忽略，不要提交。

```sh
cp .env.example .env
```

在后端目录启动数据库并安装依赖。

```sh
docker compose up -d db
uv sync
```

等 PostgreSQL 接受连接后，应用迁移并启动后端。

```sh
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

FastAPI 提供 [本地 API 文档](http://127.0.0.1:8000/docs)。

### 2. 启动 Web

从项目根目录进入 `web/day-weave-app`，把 `.env.example` 复制为 `.env.local` 并核对本地地址。真实 `.env.local` 已被 Git 忽略。

```sh
cp .env.example .env.local
```

在前端目录安装依赖并启动开发服务器。

```sh
pnpm install
pnpm dev
```

打开 [本地工作台](http://localhost:3000/home)。浏览器访问地址的协议、主机和端口要与 `APP_ORIGIN` 一致。

### 3. 登录工作台

首次使用时，在 FastAPI 的 API 文档中调用 `POST /api/v1/auth/register`，提交 `username`、`email` 和 `password` 创建本地测试账号。

打开登录页，用测试账号的邮箱和密码登录。登录成功后，BFF 写入 HttpOnly 会话 Cookie，浏览器进入 `/home`。未登录或会话过期时，访问工作台会跳转到 `/login`。[本地登录页](http://localhost:3000/login)

## 测试和构建

后端数据库集成测试使用 `dayweave_test`。首次运行时，在后端目录执行以下命令，在本地 PostgreSQL 中创建测试库。

```sh
docker compose exec -T db sh -c 'createdb -U "$POSTGRES_USER" dayweave_test'
```

将下面的连接串替换为本机测试数据库的实际配置（与 `.env` 中的账号密码一致），库名保留为 `dayweave_test`。

```sh
(
  export DATABASE_URL='postgresql+asyncpg://YOUR_USER:YOUR_PASSWORD@127.0.0.1:5433/dayweave_test'
  uv run --locked alembic upgrade head && uv run --locked pytest
)

uv run --locked pyrefly check app tests scripts
uv run --locked python -m compileall -q app tests alembic scripts
```

在 `web/day-weave-app` 下运行前端检查。

```sh
pnpm lint
pnpm exec next typegen
pnpm exec tsc --noEmit --incremental false
node --test tests/*.test.mjs
pnpm build
```

## 许可证

本项目采用 [MIT 许可证](LICENSE)。

## 当前开发边界

- Web 登录与受保护的工作台已接入后端会话。工作台在服务端调用 FastAPI 的 `/api/v1/auth/me` 查询当前用户。 [当前用户查询](web/day-weave-app/features/auth/server/current-user.ts)
- 本地联调使用 `pnpm dev`。Next.js BFF 的生产访问保护仍然生效，生产模式下请求返回 `503`。
- 后端 Agent Runtime 和只读任务工具已有实现。工作台小谱使用独立的文本聊天适配器，Agent 业务写入、自动排程、冲突重规划和执行恢复待实现。
