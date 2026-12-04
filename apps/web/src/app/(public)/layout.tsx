import type { ReactNode } from "react";
import Link from "next/link";
import { BrandMark } from "@/components/brand-mark";
import "@/features/marketing/product.css";
import "@/features/marketing/product-redesign.css";

export default function PublicLayout({ children }: { children: ReactNode }) {
  return (
    <div className="dw-public">
      <a className="dw-skip" href="#public-main">
        跳到正文
      </a>
      <header className="dw-public-nav">
        <Link href="/" className="dw-wordmark">
          <span>
            <BrandMark />
          </span>
          有谱 <small>DayWeave</small>
        </Link>
        <nav aria-label="网站导航">
          <Link href="/#features-title">产品功能</Link>
          <Link href="/guide">使用指南</Link>
          <Link className="dw-public-signin" href="/login">登录</Link>
        </nav>
      </header>
      {children}
    </div>
  );
}
