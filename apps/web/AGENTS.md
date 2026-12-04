<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->

DayWeave 的功能模块放在 `src/features/`，由 `src/app/` 组合。使用已安装的 Next.js 文档核对服务端、客户端和 Route Handler 边界。跨项目依赖和验证命令见 [项目 AGENTS.md](../../AGENTS.md)。
