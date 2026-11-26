import { brand, publicPages, publicUrl } from "../_seo/site";

export function GET() {
  const links = Object.entries(publicPages).map(
    ([path, page]) => `- [${page.title}](${publicUrl(path) ?? path})：${page.description}`,
  );
  const body = [`# ${brand}`, "", "> 个人待办管理与手动排程 Web 应用。", "", "## 公开资料", "", ...links, ""].join(
    "\n",
  );
  return new Response(body, { headers: { "Content-Type": "text/plain; charset=utf-8" } });
}
