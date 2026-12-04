"use client";

import { useState, type FormEvent } from "react";
import { ArrowDownLeft, ArrowUpRight, ReceiptText, Wallet } from "lucide-react";

type Entry = { id: number; title: string; category: string; cents: number; type: "支出" | "收入"; date: string };
const initialEntries: Entry[] = [
  { id: 1, title: "周末食材", category: "餐饮", cents: 16800, type: "支出", date: "12月12日" },
  { id: 2, title: "日常通勤", category: "交通", cents: 3600, type: "支出", date: "12月11日" },
  { id: 3, title: "本月收入", category: "收入", cents: 680000, type: "收入", date: "12月10日" },
  { id: 4, title: "家庭用品", category: "生活", cents: 8900, type: "支出", date: "12月8日" },
];
const filters = ["全部", "支出", "收入"] as const;
type Filter = (typeof filters)[number];
const money = (cents: number) => `¥ ${new Intl.NumberFormat("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(cents / 100)}`;

export default function FinancePreview() {
  const [entries, setEntries] = useState(initialEntries);
  const [filter, setFilter] = useState<Filter>("全部");
  const [showForm, setShowForm] = useState(false);
  const [message, setMessage] = useState("");
  const visible = entries.filter((entry) => filter === "全部" || entry.type === filter);
  const income = entries.filter((entry) => entry.type === "收入").reduce((sum, item) => sum + item.cents, 0);
  const spending = entries.filter((entry) => entry.type === "支出").reduce((sum, item) => sum + item.cents, 0);

  function addEntry(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const title = String(data.get("title") ?? "").trim();
    const amount = Number(data.get("amount"));
    if (!title || !Number.isFinite(amount) || amount <= 0) return;
    setEntries((current) => [{ id: Date.now(), title, category: "其他", cents: Math.round(amount * 100), type: "支出", date: "本次体验" }, ...current]);
    setFilter("全部");
    setShowForm(false);
    setMessage("已添加示例记录，刷新页面后会重置。");
  }

  return (
    <article className="dw-page dw-demo-page">
      <header className="dw-demo-heading"><div><span className="dw-demo-kicker">生活空间 / 功能预览</span><h1>生活记账</h1><p>记录日常的每一笔收支，慢慢看清钱去了哪里。</p></div><span className="dw-demo-badge">示例数据</span></header>
      <p className="dw-demo-notice" role="note">这是交互预览，金额与记录均为示例；新增内容只在当前页面生效，刷新后重置。</p>
      <div className="dw-demo-summary">
        <div><Wallet size={18} aria-hidden="true" /><span>示例结余</span><strong>{money(income - spending)}</strong><small>示例收入减去示例支出</small></div>
        <div><ArrowDownLeft size={18} aria-hidden="true" /><span>示例收入</span><strong>{money(income)}</strong><small>本月收入合计</small></div>
        <div><ArrowUpRight size={18} aria-hidden="true" /><span>示例支出</span><strong>{money(spending)}</strong><small>本月支出合计</small></div>
      </div>
      <div className="dw-demo-columns">
        <section className="dw-demo-card dw-demo-list" aria-labelledby="finance-records-title">
          <div className="dw-demo-card-head"><div><span className="dw-demo-kicker">TRANSACTIONS</span><h2 id="finance-records-title">收支明细</h2><p>每一笔生活，都是值得记下的小事。</p></div><button type="button" className="dw-demo-primary" aria-expanded={showForm} aria-controls="preview-entry-form" onClick={() => { setShowForm((open) => !open); setMessage(""); }}>{showForm ? "收起" : "＋ 记一笔"}</button></div>
          {showForm && <form id="preview-entry-form" className="dw-demo-form" aria-label="添加示例支出" onSubmit={addEntry}><label>事项（必填） <input name="title" required pattern=".*\S.*" title="请输入非空事项" maxLength={40} placeholder="例如：午餐" /></label><label>金额（元，必填） <input name="amount" type="number" inputMode="decimal" min="0.01" max="1000000" step="0.01" required placeholder="0.00" /></label><button className="dw-demo-primary" type="submit">添加示例</button></form>}
          <p className="dw-demo-feedback" role="status">{message}</p>
          <div className="dw-demo-filters" role="group" aria-label="筛选收支记录">{filters.map((name) => <button type="button" key={name} aria-pressed={filter === name} onClick={() => setFilter(name)}>{name}</button>)}</div>
          {visible.length ? <ul className="dw-demo-rows">{visible.map((item) => <li key={item.id}><span className="dw-demo-entry-icon"><ReceiptText size={17} aria-hidden="true" /></span><span className="dw-demo-entry"><strong>{item.title}</strong><small>{item.category} · {item.date}</small></span><strong className={item.type === "收入" ? "dw-demo-income" : ""}>{item.type === "收入" ? "+" : "−"}{money(item.cents)}</strong></li>)}</ul> : <p className="dw-demo-empty">暂无此类示例记录。</p>}
        </section>
        <aside className="dw-demo-side"><section className="dw-demo-card" aria-labelledby="finance-overview-title"><div className="dw-demo-card-head"><div><span className="dw-demo-kicker">OVERVIEW</span><h2 id="finance-overview-title">生活概览</h2><p>用简单的方式，了解日常收支。</p></div></div><div className="dw-demo-overview"><span>记录笔数 <strong>{entries.length} 笔</strong></span><span>收入 <strong>{money(income)}</strong></span><span>支出 <strong>{money(spending)}</strong></span></div></section><section className="dw-demo-card dw-demo-idea"><Wallet size={17} aria-hidden="true" /><div><strong>每一笔都有迹可循</strong><p>未来可在这里整理个人或家庭的生活账目。</p></div></section></aside>
      </div>
    </article>
  );
}
