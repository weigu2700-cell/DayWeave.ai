import Image from "next/image";
import Link from "next/link";
import { ArrowRight, ArrowUpRight, CalendarRange, ListTodo, UsersRound, Wallet } from "lucide-react";
import { ScheduleSample } from "./schedule-sample";

const guideLinks = [
  { href: "/guide#inbox", title: "收下待办", copy: "记下事项、时长和截止日期。", Icon: ListTodo },
  { href: "/guide#schedule", title: "安排时间", copy: "在日历空档里，为任务留出时间。", Icon: CalendarRange },
];

export default function ProductHome() {
  return (
    <main id="public-main" className="dw-public-main dw-marketing-home">
      <section className="planner-cover">
        <div className="cover-copy">
          <p className="cover-category">
            <i aria-hidden="true" />
            个人日程手帐
          </p>
          <h1>
            给想做的事，
            <br />
            留一段时间<span>。</span>
          </h1>
          <p className="cover-description">把待办和日历放在一起。看看今天的空档，为一件想做的事，留出刚刚好的时间。</p>
          <div className="cover-actions">
            <Link className="dw-public-primary" href="/home">
              进入工作台 <ArrowRight size={17} />
            </Link>
            <Link href="/guide">
              使用指南 <ArrowUpRight size={15} />
            </Link>
          </div>
        </div>
        <div className="cover-art">
          <Image src="/dayweave-paper.webp" alt="" fill preload sizes="(max-width: 760px) 95vw, 54vw" />
          <ScheduleSample />
        </div>
      </section>
      <section className="product-index" aria-labelledby="features-title">
        <h2 id="features-title">日常工作台</h2>
        <div className="index-links">
          {guideLinks.map(({ href, title, copy, Icon }) => (
            <Link href={href} key={href}>
              <Icon aria-hidden="true" />
              <span>
                <strong>{title}</strong>
                <small>{copy}</small>
              </span>
              <ArrowUpRight size={17} />
            </Link>
          ))}
        </div>
      </section>
      <section className="product-index" aria-labelledby="future-title">
        <div>
          <h2 id="future-title">生活实验室</h2>
          <p>功能预览 · 示例数据刷新后重置</p>
        </div>
        <div className="index-links">
          <Link href="/preview/family">
            <UsersRound />
            <span>
              <strong>家庭空间</strong>
              <small>看看家人的日程与共同事项。</small>
            </span>
            <ArrowUpRight size={17} />
          </Link>
          <Link href="/preview/finance">
            <Wallet />
            <span>
              <strong>生活记账</strong>
              <small>记录一笔开支，查看消费明细。</small>
            </span>
            <ArrowUpRight size={17} />
          </Link>
        </div>
      </section>
      <footer className="dw-public-footer">
        <span>有谱 DayWeave</span>
        <Link href="/guide">
          使用指南 <ArrowUpRight size={14} />
        </Link>
      </footer>
    </main>
  );
}
