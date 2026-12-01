<div align="center">

# 有谱 · DayWeave.ai

**让每一件待办，都有合适的时间。**

Your personal AI agent for tasks, calendars, and intelligent scheduling.

[![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs)](https://nextjs.org/)
[![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)

[产品介绍](#产品介绍) ·
[核心功能](#核心功能) ·
[快速开始](#快速开始) ·
[技术架构](#技术架构) ·
[开发路线](#开发路线) ·
[二次开发](#二次开发)

</div>

---

## 产品介绍

有谱（DayWeave.ai）是一款面向个人事务与时间管理的 AI Agent 应用，旨在将任务管理、日历、智能排程和个人助手整合到同一个工作空间中。

待办清单告诉我们需要做什么，日历告诉我们什么时候有空。但真正困难的是，如何在有限且不断变化的时间里，为每一件事找到合适的执行时间。

有谱希望解决这个问题。

用户不必反复在待办清单、日历和聊天工具之间切换，而是通过自然语言描述自己的事务，由智能助手理解需求、管理任务、协调时间，并在日程发生变化时提供相应的调整能力。

DayWeave is an AI-native personal productivity application that brings task management, calendars, scheduling, and a personal AI assistant into a unified workspace.

The project aims to bridge the gap between knowing what needs to be done and finding the right time to do it.

> [!NOTE]
> DayWeave 目前处于开发预览阶段（Development Preview）。任务管理、日历管理、手动排程及 Agent 基础设施已经实现，自动排程、Agent 业务写入、冲突重规划及执行恢复仍在开发中。

## 产品愿景

有谱希望建立一个持续运行的个人事务管理闭环，而不仅仅是一个带有 AI 聊天功能的待办应用。

```mermaid
flowchart LR
    A["自然语言 / 截图"] --> B["理解用户意图"]
    B --> C["管理任务与日历"]
    C --> D["智能排程"]
    D --> E["执行与跟进"]
    E --> F["冲突重规划"]
    F --> D
```

最终希望实现这样的使用体验：

- 告诉小谱明天需要完成哪些事情，由它整理成任务并安排时间。
- 提供一张包含会议、课程或活动安排的截图，由系统识别并管理相关事务。
- 当临时会议打乱原有计划时，自动调整允许移动的任务安排。
- 当一天的可用时间不足时，保留未完成的任务，并明确提示剩余工作量。
- 当任务未按计划完成时，帮助用户重新安排，而不是让待办不断堆积。

这些场景代表项目的长期产品方向，并非当前版本全部已经支持的功能。

---

## 核心功能

### 我的一天 · My Day

统一查看当天的任务与日历安排。

- 查看今日事务与时间安排。
- 快速创建待办任务。
- 查看尚未安排时间的任务。
- 在指定时间窗口内进行手动排程。
- 在同一个工作台中协调任务与日历。

### 任务管理 · Task Management

独立管理用户需要完成的事务，而不是将任务简单等同于日历事件。

- 创建、查询与编辑任务。
- 搜索、筛选与排序。
- 设置预计工作量。
- 设置任务优先级。
- 设置最早开始时间。
- 设置期望完成时间与截止时间。
- 管理任务完成、进行中及取消状态。
- 查看与取消已有排程。

### 日历管理 · Calendar

在统一时间视图中管理固定事务和任务安排。

- 日视图与周视图。
- 创建、编辑与删除日历事件。
- 查看任务时间块。
- 调整已有时间安排。
- 检测日程时间冲突。
- 校验任务时间约束。

### 手动排程 · Manual Scheduling

当前版本支持在用户选择的时间窗口内，为任务寻找满足约束且不存在冲突的完整时间区间。

排程过程会考虑：

- 任务预计工作量。
- 最早开始时间。
- 截止时间。
- 已有日历事件。
- 已安排的任务时间块。

无法找到满足条件的时间区间时，系统会保留原任务，由用户重新选择时间。

### 小谱 · AI Assistant

小谱是 DayWeave 的个人 AI 助手。

当前开发环境支持文本对话，可以提供事务整理、任务分析与时间规划建议。

后端已经实现自研 Agent Runtime 和只读任务查询工具，为后续接入真实业务操作提供基础。

当前工作台聊天入口尚未接入完整的 Python Agent Runtime，聊天内容不会直接创建任务或修改日历。

### 功能状态

| 功能 | 当前状态 |
| --- | --- |
| 用户认证与会话管理 | 已实现 |
| 任务创建与查询 | 已实现 |
| 任务编辑与状态管理 | 已实现 |
| 日历事件管理 | 已实现 |
| 日历日视图与周视图 | 已实现 |
| 手动任务排程 | 已实现 |
| 时间冲突检测 | 已实现 |
| 任务时间约束校验 | 已实现 |
| 小谱文本聊天 | 开发预览 |
| 自研 Agent Runtime | 已实现基础能力 |
| Agent 只读业务工具 | 已实现 |
| 任务创建业务幂等 | 已实现后端基础 |
| Agent 业务写入工具 | 计划中 |
| 自然语言创建任务 | 计划中 |
| 截图事务识别 | 计划中 |
| 自动智能排程 | 计划中 |
| 任务拆分与部分排程 | 计划中 |
| 自动冲突重规划 | 计划中 |
| Agent 执行恢复 | 计划中 |
| 持续任务跟进 | 计划中 |

---

## 核心设计

### 任务与日历分离

DayWeave 将任务、固定日历事件与任务时间块作为不同的业务对象进行管理。

- **Task**：用户需要完成的一件事情。
- **CalendarEvent**：已经占用某段时间的固定事务。
- **TaskTimeBlock**：为完成某个任务而分配的具体执行时间。

一个任务可以独立于排程存在，也可以拥有多个执行时间块。

```mermaid
erDiagram
    USER ||--o{ TASK : owns
    USER ||--o{ CALENDAR_EVENT : owns
    TASK ||--o{ TASK_TIME_BLOCK : contains
    USER ||--o{ TASK_CREATE_REQUEST : owns
    USER ||--o{ USER_SESSION : authenticates
```

这种设计使任务能够在时间安排发生变化时保持独立身份，而不是通过删除和重新创建任务来调整日程。

### 约束驱动的排程

DayWeave 将排程约束分为硬约束和软约束。

#### Hard Constraints

必须满足的业务约束：

- 不早于任务的最早开始时间。
- 不晚于任务的截止时间。
- 不与已有有效安排产生冲突。
- 时间块必须拥有合法的开始和结束时间。
- 已经开始的安排不能被随意移动。

#### Soft Constraints

未来排程算法需要尽可能满足的偏好：

- 优先安排重要任务。
- 尽可能在期望完成时间之前完成。
- 减少任务时间碎片。
- 符合用户的时间偏好。
- 减少对已有安排的不必要调整。

排程计算由确定性的业务逻辑负责，LLM 不能作为判断排程正确性的唯一依据。

### 自研 Agent Runtime

DayWeave 没有将 Agent 核心执行流程完全交给第三方 Agent 框架，而是基于 OpenAI Responses API 实现了独立的 Agent Runtime。

这样可以更明确地控制模型交互、工具执行、上下文管理、资源消耗和业务可靠性。

目前已经实现的能力包括：

- Native Tool Calling。
- LLM Gateway 与模型供应商协议适配。
- 多轮 Agent Loop。
- Tool Registry。
- Tool Executor。
- 工具参数校验。
- Function Call 与 Tool Result 对齐。
- Context History 与历史回放。
- Execution Budget。
- Token Usage 统计。
- 工具调用次数限制。
- 执行轮次限制。
- Deadline 与超时控制。
- 异步任务取消传播。
- 工具授权。
- 可信 ExecutionContext。
- 用户资源隔离。
- 结构化异常处理。

```mermaid
flowchart TD
    Runtime["Agent Runtime"]

    Runtime --> Gateway["LLM Gateway"]
    Runtime --> Context["Context History"]
    Runtime --> Budget["Execution Budget"]
    Runtime --> Executor["Tool Executor"]

    Gateway --> Provider["Model Provider"]
    Executor --> Registry["Tool Registry"]
    Registry --> Handler["Tool Handler"]
    Handler --> Service["Business Service"]
    Service --> Repository["Repository"]
    Repository --> Database[("PostgreSQL")]
```

Runtime 不直接依赖具体业务模型。

模型供应商通过 Gateway 接入，业务能力通过 Tool Handler 接入，业务规则与数据一致性由后端 Service 和数据库维护。

### Agent Reliability

AI Agent 不仅需要能够调用工具，还需要保证业务操作正确、可控且能够处理异常。

DayWeave 重视以下工程问题：

#### Authorization

用户身份来自可信的服务器会话或执行上下文，而不是模型生成的工具参数。

所有私有业务资源的访问均受到用户范围约束。

#### Idempotency

同一个逻辑业务操作不应因为网络异常、超时或重试而产生重复资源。

当前后端任务创建已经支持基于 PostgreSQL 联合唯一约束、请求指纹和原子事务的业务幂等机制。

```mermaid
flowchart TD
    A["Create Task Request"] --> B{"Try Claim"}

    B -->|Success| C["Create Task"]
    C --> D["Save Original Result"]
    D --> E["Atomic Commit"]

    B -->|Conflict| F["Load Existing Request"]
    F --> G{"Same Request Hash?"}

    G -->|Yes| H["Replay Original Result"]
    G -->|No| I["Reject Idempotency Conflict"]
```

#### Transaction Consistency

任务创建、幂等记录和首次执行结果需要在同一个事务中完成。

Agent Run 不应该在模型请求及网络等待期间长期持有业务数据库事务。

#### Execution Recovery

写入超时不一定意味着业务操作失败。

项目后续将引入稳定的操作身份和执行结果确认机制，使系统能够区分已确认成功、已确认失败以及结果未知，并在明确的恢复流程中复用原始操作身份和业务参数。

---

## 技术栈

### Frontend

| Technology | Purpose |
| --- | --- |
| Next.js 16 | App Router、SSR、路由与 BFF |
| React 19 | 用户界面与交互 |
| TypeScript | 静态类型与业务契约 |
| Tailwind CSS | 样式系统 |
| shadcn/ui | 基础 UI 组件 |
| pnpm | 依赖管理 |

### Backend

| Technology | Purpose |
| --- | --- |
| Python 3.14 | 后端开发语言 |
| FastAPI | HTTP API |
| Pydantic v2 | 数据校验与业务 DTO |
| SQLAlchemy Async | 异步 ORM 与数据库访问 |
| PostgreSQL | 关系型数据存储 |
| Alembic | 数据库迁移 |
| OpenAI Python SDK | 模型调用与 Responses API |
| Custom Agent Runtime | Agent 执行与工具调用 |
| uv | Python 环境及依赖管理 |
| pytest | 自动化测试 |
| Pyrefly | 静态类型检查 |
| Docker Compose | 本地数据库环境 |

---

## 技术架构

DayWeave 采用模块化单体架构（Modular Monolith）。

前端负责产品界面、页面组合及 BFF，后端负责业务规则、数据持久化、Agent 执行及排程计算。

```mermaid
flowchart TD
    User["User"] --> Web["Next.js Web Application"]

    subgraph Frontend
        Web --> Features["Feature Modules"]
        Features --> BFF["Next.js BFF"]
    end

    BFF --> API["FastAPI"]

    subgraph Backend
        API --> Services["Business Services"]
        Services --> Protocol["Repository Protocols"]
        Protocol --> Repositories["Repositories"]
        Services --> Scheduling["Scheduling Engine"]

        Runtime["Agent Runtime"] --> Gateway["LLM Gateway"]
        Runtime --> Tools["Tool Executor"]
        Tools --> Handler["Business Tool Handlers"]
        Handler --> Services
    end

    Gateway --> LLM["LLM Provider"]
    Repositories --> DB[("PostgreSQL")]
```

当前工作台的小谱文本聊天使用独立的服务端模型适配器，尚未连接图中后端 Agent Runtime 的完整业务执行链路。

### 架构原则

- 按业务职责划分模块。
- HTTP API 与 Agent Handler 复用业务服务。
- 使用 Protocol 明确模块之间的接口。
- 通过 Composition Root 装配业务依赖。
- Service 管理明确的事务边界。
- Repository 负责数据访问，不自行提交事务。
- 排程计算与数据库持久化分离。
- Agent Runtime 与模型供应商协议解耦。
- 用户身份和业务权限由可信后端维护。
- 前端按 Feature 组织业务代码。
- 保持 Next.js Server Component 与 Client Component 的合理边界。
- 避免没有实际业务需求的抽象与基础设施。

---

## 项目结构

```text
DayWeave/
├── backend/
│   └── day-waeve-server/
│       ├── app/
│       │   ├── main.py
│       │   ├── composition.py
│       │   ├── api/
│       │   ├── agent/
│       │   │   ├── budget/
│       │   │   ├── context/
│       │   │   ├── gateway/
│       │   │   ├── runtime/
│       │   │   ├── tools/
│       │   │   └── protocol.py
│       │   ├── core/
│       │   ├── db/
│       │   ├── domain/
│       │   ├── protocol/
│       │   ├── repositories/
│       │   ├── scheduling/
│       │   ├── schemas/
│       │   └── services/
│       ├── alembic/
│       ├── scripts/
│       ├── tests/
│       ├── compose.yaml
│       ├── pyproject.toml
│       └── uv.lock
│
├── web/
│   └── day-weave-app/
│       ├── app/
│       │   ├── (auth)/
│       │   ├── (public)/
│       │   ├── (workspace)/
│       │   ├── api/
│       │   ├── llms.txt/
│       │   ├── robots.ts
│       │   └── sitemap.ts
│       ├── components/
│       ├── features/
│       │   ├── auth/
│       │   ├── calendar/
│       │   ├── chat/
│       │   ├── marketing/
│       │   └── tasks/
│       ├── hooks/
│       ├── lib/
│       ├── providers/
│       ├── types/
│       ├── public/
│       ├── tests/
│       ├── package.json
│       └── pnpm-lock.yaml
│
├── .agents/
│   └── skills/
│       └── dayweave-development/
│           └── SKILL.md
│
├── docs/
│   ├── architecture.md
│   ├── business-rules.md
│   ├── engineering-standards.md
│   ├── agent-guide.md
│   └── local-development.md
│
├── AGENTS.md
├── llms.txt
└── README.md
```

### 后端模块职责

| Module | Responsibility |
| --- | --- |
| `api` | HTTP 路由、认证依赖与响应映射 |
| `agent` | 模型交互、上下文、预算及工具执行 |
| `core` | 配置、安全、限流、异常和幂等基础能力 |
| `db` | 数据库连接、ORM Base 与 Session Factory |
| `domain` | 业务实体与持久化模型 |
| `protocol` | 业务服务与数据访问接口 |
| `repositories` | 数据库访问 |
| `scheduling` | 时间区间计算与排程约束 |
| `schemas` | Pydantic 数据契约 |
| `services` | 业务规则与事务操作 |
| `composition.py` | Service 与 Repository 的依赖装配 |

### 前端模块职责

| Module | Responsibility |
| --- | --- |
| `app` | 路由、页面组合、布局、SEO 与 BFF |
| `features` | 按业务划分的组件、请求、类型与逻辑 |
| `components` | 基础 UI 与共享组件 |
| `hooks` | 跨业务共享 Hooks |
| `lib` | 请求封装及通用基础能力 |
| `providers` | React Context Provider |
| `types` | 跨业务共享类型 |

详细的工程架构与依赖关系见 [Architecture](docs/architecture.md)。

---

## 快速开始

### 环境要求

请确保本地已经安装：

- Python 3.14
- uv
- Node.js 24
- pnpm（版本以 `package.json` 为准）
- Docker
- Docker Compose

以下命令假设你已经获取完整的 DayWeave 项目，并位于项目根目录。

### 1. 配置后端环境

进入后端目录：

```bash
cd backend/day-waeve-server
```

创建 `.env` 文件：

```dotenv
POSTGRES_USER=dayweave
POSTGRES_PASSWORD=dayweave_local
POSTGRES_DB=dayweave

DATABASE_URL=postgresql+asyncpg://dayweave:dayweave_local@127.0.0.1:5433/dayweave
```

以上数据库用户名和密码仅用于本地开发示例，不应在生产环境中使用。

如果已经存在数据库，请使用实际数据库配置。

### 2. 启动 PostgreSQL

```bash
docker compose up -d db
```

安装 Python 依赖：

```bash
uv sync --locked
```

执行数据库迁移：

```bash
uv run alembic upgrade head
```

### 3. 启动 FastAPI

```bash
uv run uvicorn app.main:app \
  --reload \
  --host 127.0.0.1 \
  --port 8000
```

启动后可以访问：

- FastAPI: http://127.0.0.1:8000
- Swagger UI: http://127.0.0.1:8000/docs
- OpenAPI: http://127.0.0.1:8000/openapi.json

### 4. 配置前端环境

打开另一个终端，从项目根目录进入前端：

```bash
cd web/day-weave-app
```

创建 `.env.local` 文件：

```dotenv
FASTAPI_BASE_URL=http://127.0.0.1:8000
APP_ORIGIN=http://localhost:3000
```

安装依赖：

```bash
pnpm install --frozen-lockfile
```

启动前端：

```bash
pnpm dev
```

访问：

```text
http://localhost:3000
```

### 5. 创建本地测试账号

当前版本可以通过 FastAPI Swagger UI 创建本地测试账号。

打开：

```text
http://127.0.0.1:8000/docs
```

调用：

```http
POST /api/v1/auth/register
```

根据实际接口契约填写 `username`、`email` 和 `password`。

注册完成后，访问：

```text
http://localhost:3000/login
```

登录后即可进入工作台。

### 6. 配置 AI 模型（可选）

如果需要体验开发环境中的小谱文本聊天，可以在前端 `.env.local` 中配置：

```dotenv
OPENAI_API_KEY=
OPENAI_CHAT_MODEL=
```

如果需要调试后端 Agent Gateway，可以在后端 `.env` 中配置：

```dotenv
DASHSCOPE_API_KEY=
DASHSCOPE_BASE_URL=
LLM_MODEL=
LLM_TIMEOUT=
```

具体模型名称、供应商地址及超时配置以实际使用的模型服务和项目配置为准。

请勿将真实 API Key 提交到 Git 仓库。

> [!IMPORTANT]
> 当前版本主要用于本地开发与技术预览。生产模式下的 BFF 访问限制仍需进一步完善，请不要将开发环境直接作为面向公众的生产服务部署。

更完整的配置和测试说明见 [Local Development](docs/local-development.md)。

---

## 开发与测试

### 后端测试

进入后端目录：

```bash
cd backend/day-waeve-server
```

首次运行数据库集成测试前，创建独立测试数据库：

```bash
docker compose exec -T db sh -c \
  'createdb -U "$POSTGRES_USER" dayweave_test'
```

使用独立测试数据库应用迁移并执行回归：

```bash
(
  export DATABASE_URL=postgresql+asyncpg://dayweave:dayweave_local@127.0.0.1:5433/dayweave_test

  uv run --locked alembic upgrade head &&
  uv run --locked pytest
)
```

执行 Agent 模块测试：

```bash
uv run --locked pytest tests/agent
```

执行静态类型检查：

```bash
uv run --locked pyrefly check app tests scripts
```

执行 Python 编译检查：

```bash
uv run --locked python -m compileall -q app tests alembic scripts
```

### 前端检查

进入前端目录：

```bash
cd web/day-weave-app
```

执行 ESLint：

```bash
pnpm lint
```

生成 Next.js 路由类型：

```bash
pnpm exec next typegen
```

执行 TypeScript 类型检查：

```bash
pnpm exec tsc --noEmit --incremental false
```

执行现有前端测试：

```bash
node --test tests/*.test.mjs
```

执行生产构建：

```bash
pnpm build
```

### 测试原则

DayWeave 重视业务行为的正确性，而不仅仅是代码覆盖率。

测试重点包括：

- 模型供应商协议适配。
- 工具参数校验。
- Agent 执行预算。
- 上下文历史完整性。
- 超时与取消传播。
- 用户资源隔离。
- 数据库事务回滚。
- 并发幂等行为。
- 任务生命周期。
- 时间约束校验。
- 日历冲突检测。
- 前后端 API 兼容性。

涉及数据库约束、事务及并发行为的测试使用真实 PostgreSQL，避免仅依赖 Mock 验证数据库行为。

---

## 开发路线

### Phase 1 — Application Foundation

- [x] 前后端基础架构
- [x] 用户认证与会话管理
- [x] 工作台与响应式布局
- [x] 任务管理
- [x] 日历事件管理
- [x] 任务时间块
- [x] 手动排程
- [x] 时间冲突检测
- [x] 工程目录与模块职责整理

### Phase 2 — Agent Infrastructure

- [x] LLM Gateway
- [x] Native Tool Calling
- [x] Tool Registry
- [x] Tool Executor
- [x] Agent Loop
- [x] Context History
- [x] Execution Budget
- [x] Deadline & Cancellation
- [x] Tool Authorization
- [x] Trusted Execution Context
- [x] Read-only Business Tool
- [x] Task Creation Idempotency
- [ ] Business Operation Identity
- [ ] Agent Write Tools
- [ ] Execution Persistence
- [ ] Execution Recovery

### Phase 3 — Intelligent Scheduling

- [x] 时间区间计算
- [x] 基础排程约束校验
- [x] 手动排程
- [ ] 用户时间偏好
- [ ] 可用时间窗口计算
- [ ] 任务优先级排序策略
- [ ] 剩余工作量计算
- [ ] 任务拆分
- [ ] 部分排程
- [ ] 自动排程
- [ ] 时间块锁定
- [ ] 自动冲突重规划
- [ ] 排程并发一致性

### Phase 4 — Agent Business Integration

- [ ] 自然语言创建任务
- [ ] 自然语言管理日历
- [ ] 自然语言生成时间计划
- [ ] Agent 与排程引擎集成
- [ ] Agent 业务执行结果反馈
- [ ] 多业务操作一致性
- [ ] 未知执行结果确认
- [ ] 截图与多模态事务识别

### Phase 5 — Personal Productivity

- [ ] 用户偏好管理
- [ ] 学习与工作计划
- [ ] 任务执行跟进
- [ ] 未完成任务重新安排
- [ ] 移动端交互优化
- [ ] 日程提醒
- [ ] 生产环境部署
- [ ] 真实用户反馈与产品迭代

---

## 二次开发

DayWeave 希望为个人开发者、全栈工程师和 AI Agent 开发者提供一个清晰、可理解、可扩展的项目基础。

你可以基于现有架构探索：

- AI Agent Application Development。
- Agent Runtime Engineering。
- Native Tool Calling。
- Agent Reliability。
- Task Management Systems。
- Calendar Applications。
- Intelligent Scheduling。
- Personal Productivity Applications。
- Full-stack AI Applications。

### 工程文档

开始开发之前，建议阅读以下文档。

| Document | Description |
| --- | --- |
| [Architecture](docs/architecture.md) | 系统架构、目录结构与模块依赖 |
| [Business Rules](docs/business-rules.md) | 业务对象、产品规则与业务不变量 |
| [Engineering Standards](docs/engineering-standards.md) | 命名规范、事务、安全与测试约束 |
| [Local Development](docs/local-development.md) | 本地启动、配置与测试说明 |
| [Agent Guide](docs/agent-guide.md) | 项目导航与 AI 辅助二次开发 |
| [AGENTS.md](AGENTS.md) | Coding Agent 项目级开发指令 |

### 扩展 Agent Tool

新的业务工具应遵循现有 Tool Calling 与业务依赖边界。

推荐开发流程：

1. 明确工具需要提供的业务能力。
2. 检查现有 Service Protocol。
3. 定义工具参数及校验规则。
4. 实现 Tool Handler。
5. 通过可信 ExecutionContext 获取用户身份。
6. 接入已有 Tool Registry。
7. 验证异常处理、权限与业务结果。
8. 执行相关测试与全量回归。

避免在 Tool Handler 中直接编写数据库查询或重复实现已有业务规则。

### 扩展排程能力

排程算法应该与模型调用和数据库写入解耦。

推荐将计算逻辑组织在 `app/scheduling/`，由业务服务负责提供输入、验证方案与持久化结果。

排程算法不应直接依赖：

- FastAPI Request。
- SQLAlchemy Session。
- Agent Runtime。
- LLM Gateway。

所有排程方案必须满足业务硬约束，并在写入时保证最新数据状态下的正确性。

---

## AI-Friendly Development

DayWeave 提供面向 Coding Agent 和 AI 辅助开发的项目文档。

项目不仅希望方便开发者阅读，也希望 AI 能够快速理解：

- 项目正在解决什么问题。
- 哪些功能已经实现。
- 哪些功能仍在开发。
- 核心业务规则是什么。
- 各模块应该承担什么职责。
- 如何安全地扩展现有功能。
- 如何验证代码修改的正确性。

### AGENTS.md

[AGENTS.md](AGENTS.md) 是项目级 Coding Agent 开发入口。

其中记录了：

- 项目结构。
- 技术栈。
- 模块依赖约束。
- 核心业务边界。
- 安全与事务规则。
- 本地验证命令。
- 开发文档索引。

### llms.txt

[llms.txt](llms.txt) 提供面向语言模型的项目介绍与文档索引。

AI 可以通过该文件快速定位项目架构、业务规则和开发指南，减少读取无关源码的成本。

### Agent Skill

项目提供 `dayweave-development` Skill，用于帮助支持 Agent Skills 的工具理解并扩展 DayWeave。

```text
.agents/
└── skills/
    └── dayweave-development/
        └── SKILL.md
```

查看 [DayWeave Development Skill](.agents/skills/dayweave-development/SKILL.md)。

Skill 包含：

- 项目架构导航。
- 业务功能定位。
- Agent Tool 扩展流程。
- 前后端模块开发规范。
- 数据库与事务安全约束。
- 代码审查与验证流程。

在支持 Agent Skills 的 Coding Agent 中，可以通过项目级 Skill 发现机制加载，或者明确指定对应的 `SKILL.md` 文件。

例如：

```text
Use the dayweave-development skill.

Read AGENTS.md and the relevant architecture documentation.

Implement a calendar query tool using the existing Agent Runtime,
business protocols, and trusted execution context.

Preserve user isolation, transaction boundaries, and existing API contracts.

Run the relevant tests and report the changes.
```

也可以使用中文描述需求：

```text
使用 dayweave-development Skill。

阅读项目 AGENTS.md、架构文档和业务规则。

基于现有 Agent Runtime，为 DayWeave 增加日历查询工具。

复用现有业务接口，不重复实现数据访问逻辑。
保持用户资源隔离，不改变已有事务和 API 契约。

完成后运行相关测试，并报告修改内容及验证结果。
```

AI 辅助开发应遵循现有工程规范，而不是自行引入新的架构或改变核心业务语义。

---

## Contributing

欢迎通过 Issue 或 Pull Request 讨论问题、改进功能和完善文档。

在提交修改之前，请遵循以下原则：

1. 阅读项目架构与业务规则。
2. 优先复用现有模块。
3. 保持文件命名与工程规范一致。
4. 避免不必要的依赖和抽象。
5. 不擅自改变公开 API 契约。
6. 不修改已经应用的数据库迁移。
7. 为新增业务行为提供必要的测试。
8. 保持用户隔离、事务与数据一致性。
9. 执行相关静态检查与回归测试。
10. 明确说明改动范围、设计选择和已知限制。

对于涉及 Agent Runtime、排程算法、执行恢复、数据库结构或核心业务规则的重大改动，建议先通过 Issue 讨论设计方案。

---

## Security

DayWeave 涉及个人任务、日历、认证会话和 AI 模型调用，因此安全性是项目的重要工程约束。

请勿在公开 Issue、Pull Request 或日志中包含：

- 用户密码。
- Session Token。
- API Key。
- 数据库凭证。
- 私人任务及日历数据。
- 其他敏感个人信息。

当前项目处于开发阶段，不建议未经安全审查直接部署为公开生产服务。

发现安全问题时，请避免公开可直接利用的敏感细节，并通过仓库维护者提供的适当渠道报告。

---

## License

项目授权方式以仓库中的 `LICENSE` 文件为准。

如果当前仓库尚未提供许可证，请勿将代码公开可见等同于已经获得修改、分发或商业使用授权。

---

## Keywords

AI Agent · Personal AI Assistant · Agent Runtime · Agent Harness ·
Task Management · Calendar Management · Intelligent Scheduling ·
Automatic Scheduling · Time Blocking · Time Management ·
Personal Productivity · Native Tool Calling · Agent Reliability ·
Business Idempotency · Execution Recovery · Agent Skills ·
Next.js · React · TypeScript · FastAPI · Python · PostgreSQL

---

<div align="center">

### 有谱 · DayWeave.ai

**让事务井然有序，让时间真正属于自己。**

Make time for what matters.

如果这个项目对你有帮助，欢迎 Star，关注项目的后续发展。

</div>