import Link from "next/link";
import type { ReactNode } from "react";
import "@/app/(workspace)/_components/styles/workspace-glass.css";
import "@/app/(workspace)/_components/styles/workspace-desktop.css";
import "@/app/(workspace)/_components/styles/workspace-family.css";
import "@/app/(workspace)/_components/styles/workspace-monochrome.css";
import "@/app/(workspace)/_components/styles/workspace-preview.css";

export default function PreviewFrame({ children, current }: { children: ReactNode; current: "family" | "finance" }) {
  return <main id="public-main" className="dw-workspace dw-family dw-preview-standalone"><nav aria-label="功能预览导航" className="dw-preview-standalone-nav"><Link href="/preview/family" aria-current={current === "family" ? "page" : undefined}>家庭空间</Link><Link href="/preview/finance" aria-current={current === "finance" ? "page" : undefined}>生活记账</Link><Link href="/">返回官网</Link></nav>{children}</main>;
}
