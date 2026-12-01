import { brand, publicPages, publicUrl, repoRawUrl } from "../_seo/site";

const repoDocs = [
  ["README", "README.md", "产品能力、仓库结构与快速开始。"],
  ["项目入口", "AGENTS.md", "工程入口规则与检查命令。"],
  ["本地开发", "docs/local-development.md", "环境配置、启动与测试步骤。"],
  ["Agent 指南", "docs/agent-guide.md", "Agent Runtime 当前能力与修改边界。"],
  ["架构", "docs/architecture.md", "模块、依赖与事务边界。"],
  ["业务规则", "docs/business-rules.md", "领域不变量与 roadmap 规则。"],
  ["工程规范", "docs/engineering-standards.md", "命名、分层与 API 约定。"],
] as const;

export function GET() {
  const links = Object.entries(publicPages).map(
    ([path, page]) => `- [${page.title}](${publicUrl(path) ?? path})：${page.description}`,
  );
  const repoLinks = repoDocs.map(
    ([title, path, description]) =>
      `- [${title}](${repoRawUrl}/${path})：${description}`,
  );
  const body = [
    `# ${brand}`,
    "",
    "> 个人待办管理与手动排程 Web 应用。",
    "",
    "## 公开资料",
    "",
    ...links,
    "",
    "## 代码与文档",
    "",
    ...repoLinks,
    "",
    "llms.txt 是文档索引提案，不是搜索排名机制。当前没有对外公开 API 或 MCP 端点。",
    "",
  ].join("\n");
  return new Response(body, { headers: { "Content-Type": "text/plain; charset=utf-8" } });
}
