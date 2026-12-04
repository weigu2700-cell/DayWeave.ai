# @dayweave/api-client

FastAPI OpenAPI 快照和生成类型是跨客户端的 API 契约。共享客户端由调用方注入 `baseUrl`、`fetch` 和可选的 Bearer 凭据获取函数，不依赖 Next.js、React、浏览器 DOM 或 Node 专用 API。

```ts
import { createApiClient } from "@dayweave/api-client";

const api = createApiClient({ baseUrl: "https://api.example.com", fetch, auth: async () => token });
const task = await api.request("/api/v1/tasks/{task_id}", {
  pathParams: { task_id: taskId },
});
```

`request<T>` 的返回值类型由调用方提供，可从 `@dayweave/api-client/schema` 导入生成类型；当前不会自动根据路径和 HTTP 方法推导响应类型。Web 浏览器仍使用现有同源 BFF。后端契约更新后，在 `apps/web` 运行 `pnpm api:sync`，使用 `pnpm api:check` 验证生成物。
