"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { CalendarDays, LayoutGrid, ListChecks } from "lucide-react";

const links = [
  { path: "/home", title: "我的一天", Icon: LayoutGrid },
  { path: "/tasks", title: "全部任务", Icon: ListChecks },
  { path: "/calendar", title: "日历", Icon: CalendarDays },
];

export default function AppSidebar() {
  const current = usePathname();
  return (
    <nav aria-label="工作区导航" className="dw-rail-nav">
      <ul>
        {links.map(({ path, title, Icon }) => (
          <li key={path}>
            <Link href={path} aria-current={current === path ? "page" : undefined}>
              <Icon className="size-4" strokeWidth={1.75} aria-hidden="true" />
              <span>{title}</span>
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
