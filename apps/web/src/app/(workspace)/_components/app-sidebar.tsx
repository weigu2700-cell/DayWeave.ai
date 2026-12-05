"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { CalendarDays, Sun, ListChecks, UsersRound, Wallet } from "lucide-react";

const links = [
  { path: "/home", title: "我的一天", Icon: Sun },
  { path: "/tasks", title: "全部任务", Icon: ListChecks },
  { path: "/calendar", title: "日历", Icon: CalendarDays },
  { path: "/family", title: "家庭", Icon: UsersRound },
  { path: "/finance", title: "记账", Icon: Wallet },
];

export default function AppSidebar() {
  const current = usePathname();

  return (
    <nav aria-label="工作区导航" className="dw-rail-nav">
      <ul className="dw-rail-nav-list">
        {links.map(({ path, title, Icon }) => (
          <li key={path}>
            {path === "/home" && <p className="rail-group-label">个人计划</p>}
            {path === "/family" && <p className="rail-group-label">生活探索</p>}
            <Link
              href={path}
              aria-label={title}
              aria-current={current === path ? "page" : undefined}
            >
              <Icon
                className="size-4 shrink-0"
                strokeWidth={1.75}
                aria-hidden="true"
              />

              <span className="dw-rail-nav-label">
                {title}
              </span>
              {(path === "/family" || path === "/finance") && <small className="dw-nav-preview">预览</small>}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
