# ADR-0001：按业务模块组织单体与共享 API 契约

## 背景

现有业务已包含认证、任务、排程及 Agent，且多个操作依赖同一 PostgreSQL 会话、用户锁与事务。Web 通过 Next.js BFF 访问 FastAPI，未来可能有其他客户端。

## 决策

- 保持单仓库和 FastAPI 模块化单体，按 identity、tasks、planning、conversations、assistant 组织代码；按实际复杂度划分层次。
- 通用 Agent Runtime 独立于业务工具；提示词、工具和助手编排归 Assistant，工具调用已有应用服务。
- 排程计算独立于持久化，应用服务保持原事务所有权。Repository 保持具体实现，不强制增加一对一接口。
- FastAPI OpenAPI 是唯一后端契约；共享 TypeScript 包提供生成类型和可注入地址、认证、传输的客户端，Web 保留现有 BFF。
- 本次保留已有 API、数据库迁移、状态语义和功能边界，不新增会话持久化服务或客户端产品。

## 取舍与后续

Tasks 与 Planning 因原子事务仍共享模型和依赖，暂不为目录隔离重写业务。部分既有服务使用 ORM 对象与应用 DTO；进一步分离以真实业务需求为前提。`apps/api/compose.yaml` 暂不移动：已有数据库容器使用旧 Compose 项目名，当前目录默认名称不同，盲目迁移可能切换数据卷。应先核对实际数据库卷并另行制定迁移方案。现有生产 BFF 限制保持不变。
