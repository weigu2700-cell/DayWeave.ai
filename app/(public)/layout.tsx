import type { ReactNode } from "react";
import Link from "next/link";
import { Flower2 } from "lucide-react";
import "@/presentation/public/product.css";

export default function PublicLayout({ children }: { children: ReactNode }) {
  return (
    <div className="dw-public">
      <a className="dw-skip" href="#public-main">
        跳到正文
      </a>
      <header className="dw-public-nav">
        <Link href="/" className="dw-wordmark">
          <span>
            <Flower2 aria-hidden="true" />
          </span>
          有谱 <small>DayWeave</small>
        </Link>
        <nav aria-label="网站导航">
          <Link href="/guide">使用指南</Link>
          <Link href="/login">登录</Link>
        </nav>
      </header>
      {children}
    </div>
  );
}
