# DayWeave 当前架构

DayWeave 是单仓库模块化单体。Next.js 提供页面、SSR 和同源 BFF；FastAPI 承担认证、业务、排程和助手能力；PostgreSQL 保存业务数据。浏览器经 Next.js BFF 访问后端，其他客户端可按现有 Bearer 会话契约调用 FastAPI。生产环境现有限制仍然生效。

```text
浏览器 → Next.js BFF → FastAPI /api/v1 → 应用服务 → Repository → PostgreSQL
                              ├─ Identity
                              ├─ Tasks ↔ Planning（共享会话和事务边界）
                              ├─ Conversations（当前只有模型）
                              └─ Assistant → Agent Runtime → 工具 → 业务用例
```

## 后端

```text
apps/api/app/
├── main.py                  # 兼容 app.main:app
├── bootstrap/               # 应用工厂、生命周期、路由和装配
├── api/                     # 认证依赖、验证错误映射
├── core/                    # 配置、安全、全局错误、幂等哈希
├── infrastructure/          # 数据库、模型注册、限流
├── modules/
│   ├── identity/            # 认证、用户、会话
│   ├── tasks/               # 任务与创建幂等
│   ├── planning/            # 日历、时间块、排程和 Agenda
│   ├── conversations/       # 会话与消息模型
│   └── assistant/           # 助手 HTTP、编排、提示词及业务工具
└── agent/                   # 通用 Runtime、模型网关和工具协议
```

模块按实际需要使用 `api/`、`application/`、`domain/` 和 `infrastructure/`。HTTP 和工具通过业务接口复用服务，服务直接使用具体 Repository。Pydantic DTO 位于应用层以供路由、服务和工具复用。`bootstrap/composition.py` 负责把同一 Session 注入一个业务操作；Repository 不提交事务。

Identity 的认证解析完成短读取事务。任务创建及幂等结果在同一事务中写入；创建与后续排程分别提交。任务编辑、固定日程和排程沿用用户行锁及原有快照校验。Agent 模型往返不持有业务事务，每次工具调用单独打开短 Session。排程引擎位于 `modules/planning/domain/engine/`，不依赖 HTTP、数据库 Session 或模型。

Assistant 构造提示词、工具和运行预算，并将业务结果映射到响应。`app/agent` 不依赖任何业务模块，保留网关、工具执行及 Runtime 机制。Conversation 和 Message 当前仅有 ORM 模型与数据库约束，尚无持久化服务或对话 API。

## 前端与共享包

`apps/web/src/app/` 组合页面、布局和 BFF；`features/` 负责业务界面；`components/`、`hooks/`、`lib/`、`providers/` 和 `types/` 提供公共 Web 能力。服务端模块处理凭证、同源校验与后端转发。Web 客户端仍请求同源 BFF，不直接绕开认证保护。

`packages/ui` 提供 React Web 基础组件。`packages/api-client` 保存从 FastAPI 导出的 OpenAPI 快照、生成的 TypeScript 类型和可注入传输、地址与认证的客户端。客户端不读取 Cookie，不包含 React 或 Next.js 依赖。非 TypeScript 客户端可依据同一 OpenAPI 生成适配代码。

## 配置与运行

后端 `.env` 位于 `apps/api`，Web `.env.local` 位于 `apps/web`。根目录 `python3 scripts/dev.py` 启动两个开发进程。开发数据库 Compose 文件暂保留在 `apps/api/compose.yaml`：现有数据库由旧项目名启动，迁移文件或默认项目名可能导致使用另一个数据卷；执行 Compose 命令前需明确核对项目名与卷。详见 [本地开发](local-development.md) 和 [架构决策](adr/0001-arch02-modular-monolith.md)。
