"use client";

import { useState } from "react";
import { CalendarDays, Check, House, UsersRound } from "lucide-react";

const members = ["全部成员", "我", "小林", "小满"] as const;
type Member = (typeof members)[number];
const initialItems = [
  { id: 1, title: "准备周末晚餐", person: "我", time: "今天 · 18:00", done: false },
  { id: 2, title: "接小满下课", person: "小林", time: "明天 · 16:30", done: false },
  { id: 3, title: "整理家庭采购清单", person: "我", time: "周六 · 上午", done: true },
];

export default function FamilyPreview() {
  const [member, setMember] = useState<Member>("全部成员");
  const [items, setItems] = useState(initialItems);
  const visible = items.filter((item) => member === "全部成员" || item.person === member);
  const remaining = items.filter((item) => !item.done).length;

  return (
    <article className="dw-page dw-demo-page">
      <header className="dw-demo-heading"><div><span className="dw-demo-kicker">生活空间 / 功能预览</span><h1>家庭空间</h1><p>把家里的安排放在一起，让每个人都知道接下来要做什么。</p></div><span className="dw-demo-badge">示例数据</span></header>
      <p className="dw-demo-notice" role="note">这是交互预览，所有成员和事项均为示例；操作只在当前页面生效，刷新后重置。</p>
      <div className="dw-demo-summary">
        <div><House size={18} aria-hidden="true" /><span>家庭空间</span><strong>我们的家</strong><small>共享日常 · 一起安排</small></div>
        <div><UsersRound size={18} aria-hidden="true" /><span>家庭成员</span><strong>3 <small>位</small></strong><small>一起参与生活安排</small></div>
        <div><CalendarDays size={18} aria-hidden="true" /><span>待完成事项</span><strong>{remaining} <small>项</small></strong><small>示例家庭的共同清单</small></div>
      </div>
      <div className="dw-demo-columns">
        <section className="dw-demo-card dw-demo-list" aria-labelledby="family-tasks-title">
          <div className="dw-demo-card-head"><div><span className="dw-demo-kicker">SHARED LIST</span><h2 id="family-tasks-title">共同事项</h2><p>把琐碎的小事，变成彼此看得见的安排。</p></div></div>
          <div className="dw-demo-filters" role="group" aria-label="按成员筛选事项">{members.map((name) => <button type="button" key={name} aria-pressed={member === name} onClick={() => setMember(name)}>{name}</button>)}</div>
          {visible.length ? <ul className="dw-demo-rows">{visible.map((item) => <li key={item.id}><label className="dw-family-task"><input type="checkbox" checked={item.done} onChange={() => setItems((current) => current.map((row) => row.id === item.id ? { ...row, done: !row.done } : row))} /><span className={item.done ? "is-done" : ""}><strong>{item.title}</strong><small>{item.time}</small></span></label><span className="dw-person-chip">{item.person}</span></li>)}</ul> : <p className="dw-demo-empty">这位成员暂时没有示例事项。</p>}
        </section>
        <aside className="dw-demo-side">
          <section className="dw-demo-card" aria-labelledby="family-members-title"><div className="dw-demo-card-head"><div><span className="dw-demo-kicker">PEOPLE</span><h2 id="family-members-title">家庭成员</h2><p>一个空间，共同照顾日常。</p></div></div><ul className="dw-demo-people"><li><span className="dw-demo-avatar">我</span><span><strong>我</strong><small>家庭成员</small></span></li><li><span className="dw-demo-avatar dw-demo-avatar-green">林</span><span><strong>小林</strong><small>家庭成员</small></span></li><li><span className="dw-demo-avatar dw-demo-avatar-clay">满</span><span><strong>小满</strong><small>家庭成员</small></span></li></ul></section>
          <section className="dw-demo-card dw-demo-idea"><Check size={17} aria-hidden="true" /><div><strong>给家里留一点余裕</strong><p>共同事项和成员分工都可以在这里一目了然。</p></div></section>
        </aside>
      </div>
    </article>
  );
}
