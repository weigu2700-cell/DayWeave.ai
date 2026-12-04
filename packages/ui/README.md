# @dayweave/ui

DayWeave 的 React Web 共用组件，目前提供 `button`、`input`、`card` 和 `glass.css`。它们依赖浏览器 DOM、Base UI 和 Tailwind CSS，适用于 Next.js 与其他 React Web 应用，不直接适用于 React Native 或 Flutter。

使用组件时：

```tsx
import { Button } from "@dayweave/ui/button";
import { Input } from "@dayweave/ui/input";
import { Card, CardContent } from "@dayweave/ui/card";
```

宿主应用需要引入 `@dayweave/ui/glass.css`，配置 Tailwind 扫描本包 `src`，并提供项目的主题变量（如 `--background`、`--ring`、`--radius`）。`apps/web/src/app/globals.css` 和 `apps/web/src/app/layout.tsx` 是现有接入示例。包直接导出 TypeScript 源码，构建工具需要支持编译工作区包。React 与 React DOM 由宿主提供。

当前样式令牌仍由 Web 应用维护；新增 Web 应用时应先提供相同的主题变量，或再将令牌提取到独立共享层。
