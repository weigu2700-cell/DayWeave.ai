import type { Metadata } from "next";

const configuredUrl = process.env.SITE_URL?.trim();
const origin = configuredUrl ? new URL(configuredUrl) : undefined;
if (
  origin &&
  (origin.protocol !== "https:" ||
    origin.username ||
    origin.password ||
    origin.pathname !== "/" ||
    origin.search ||
    origin.hash)
) {
  throw new Error("SITE_URL must be the HTTPS origin of the public website");
}

export const siteOrigin = origin?.origin;

export const brand = "有谱 DayWeave";

export const repoRawUrl =
  "https://raw.githubusercontent.com/weigu2700-cell/DayWeave.ai/main";

export const publicPages = {
  "/": {
    title: "个人任务管理与日历排程",
    description:
      "有谱 DayWeave 把待办、任务时间块和日历事件放在一个工作台。记录预计时长和截止时间，选择合适的时间窗口，在日历上查看和调整安排。",
  },
  "/guide": {
    title: "任务排程使用指南",
    description: "了解如何把待安排任务放进日历、设置时间约束、调整时间块，以及修改任务后如何处理失效的排程。",
  },
} as const;

export function publicUrl(path: string) {
  return siteOrigin ? new URL(path, siteOrigin).href : undefined;
}

export function pageMetadata(path: keyof typeof publicPages): Metadata {
  const { title, description } = publicPages[path];
  const url = publicUrl(path);
  const image = publicUrl("/social-card.png");
  const images = image
    ? [{ url: image, width: 1200, height: 630, alt: "有谱 DayWeave · 个人任务管理与日历排程" }]
    : undefined;
  const shareTitle = title + " | " + brand;
  return {
    title,
    description,
    robots: { index: Boolean(siteOrigin), follow: true },
    alternates: url ? { canonical: url } : undefined,
    openGraph: { type: "website", locale: "zh_CN", siteName: brand, title: shareTitle, description, url, images },
    twitter: { card: "summary_large_image", title: shareTitle, description, images },
  };
}
