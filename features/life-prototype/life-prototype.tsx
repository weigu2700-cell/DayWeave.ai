"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { ArrowUp, Bell, CalendarDays, Check, CheckCheck, ChevronDown, ChevronLeft, ChevronRight, CircleHelp, Clock3, Flower2, Heart, House, Leaf, ListChecks, Menu, MessageCircle, Plus, Settings2, ShoppingBasket, Sparkles, Sun, Users, X } from "lucide-react";
import { initialGroceries, initialItems, members, type Item, type Member } from "./data";
import "./prototype.css";
import { styles as s } from "./styles";

type View = "today" | "calendar" | "tasks" | "lists" | "family";
type Draft = { title: string; date: string; time: string; member: Member; kind: "event" | "task" };
const nav = [{ id: "today", name: "我的一天", icon: House }, { id: "calendar", name: "生活日历", icon: CalendarDays }, { id: "tasks", name: "待办事项", icon: ListChecks }, { id: "lists", name: "家庭清单", icon: ShoppingBasket }, { id: "family", name: "我的家人", icon: Users }] as const;
const memberClass: Record<Member, string> = { "我": s.sage, "陈予": s.peach, "小满": s.lilac, "全家": s.sand };
const dayNames = ["日", "一", "二", "三", "四", "五", "六"];
const dateString = (date: Date) => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
const atNoon = (value: string) => new Date(`${value}T12:00:00`);
const addDays = (value: string, count: number) => { const date = atNoon(value); date.setDate(date.getDate() + count); return dateString(date); };
const displayDate = (value: string) => { const date = atNoon(value); return `${date.getMonth() + 1} 月 ${date.getDate()} 日，星期${dayNames[date.getDay()]}`; };

function Modal({ title, children, close }: { title: string; children: React.ReactNode; close: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { const el = ref.current; el?.showModal(); return () => el?.close(); }, []);
  return <dialog ref={ref} className={s.dialog} onCancel={(e) => { e.preventDefault(); close(); }} onClick={(e) => { if (e.target === e.currentTarget) close(); }}><div className={s.dialogHeading}><h2>{title}</h2><button aria-label="关闭" onClick={close}><X size={20} /></button></div>{children}</dialog>;
}

export default function LifePrototype() {
  const [view, setView] = useState<View>("today");
  const [scope, setScope] = useState<"family" | "personal">("family");
  const [filter, setFilter] = useState<Member | "所有人">("所有人");
  const [date, setDate] = useState("2026-11-22");
  const [items, setItems] = useState(initialItems);
  const [groceries, setGroceries] = useState(initialGroceries);
  const [input, setInput] = useState("");
  const [grocery, setGrocery] = useState("");
  const [draft, setDraft] = useState<Draft | null>(null);
  const [draftError, setDraftError] = useState("");
  const [modal, setModal] = useState<"replan" | "settings" | "notifications" | "help" | null>(null);
  const [toast, setToast] = useState("");
  const [menu, setMenu] = useState(false);
  const [showDone, setShowDone] = useState(false);
  useEffect(() => { if (!toast) return; const timer = setTimeout(() => setToast(""), 3500); return () => clearTimeout(timer); }, [toast]);
  const visible = items.filter((i) => (scope !== "personal" || i.member === "我") && (filter === "所有人" || i.member === filter));
  const agenda = visible.filter((i) => i.date === date && i.time).sort((a, b) => a.time.localeCompare(b.time));
  const tasks = visible.filter((i) => i.kind === "task" && i.done === showDone);
  const doneCount = visible.filter((i) => i.kind === "task" && i.done).length;
  const conflict = items.some((i) => i.id === "4" && i.time === "16:00" && !i.done) && date === "2026-11-22" && (filter === "所有人" || filter === "我");
  const weekStart = addDays(date, -atNoon(date).getDay());
  const title = nav.find((n) => n.id === view)?.name;
  const toggleItem = (id: string) => setItems((list) => list.map((i) => i.id === id ? { ...i, done: !i.done } : i));
  const toggleGrocery = (id: string) => setGroceries((list) => list.map((i) => i.id === id ? { ...i, done: !i.done } : i));
  const go = (next: View) => { setView(next); setMenu(false); };
  function beginDraft(text = "") {
    const match = text.match(/(?:下午|晚上|上午)?\s*(\d{1,2})[点:：](\d{1,2})?/);
    let hour = match ? Number(match[1]) : 18;
    if (/(下午|晚上)/.test(text) && hour < 12) hour += 12;
    const minute = match?.[2] ? Number(match[2]) : 0;
    setDraft({ title: text || "", date: text.includes("明天") ? addDays(date, 1) : date, time: `${String(Math.min(hour, 23)).padStart(2, "0")}:${String(Math.min(minute, 59)).padStart(2, "0")}`, member: text.includes("陈予") ? "陈予" : "我", kind: "event" });
    setDraftError("");
  }
  function saveDraft(e: FormEvent) {
    e.preventDefault(); if (!draft) return;
    if (!draft.title.trim() || !draft.date || !draft.time) { setDraftError("请补全事项名称、日期和时间。"); return; }
    const next: Item = { ...draft, title: draft.title.trim(), id: crypto.randomUUID(), category: "生活日常", done: false, duration: 30 };
    setItems((list) => [...list, next]); setDate(draft.date); setDraft(null); setInput(""); setView("today"); setToast("已确认，安排已加入这一天。");
  }
  function addGrocery(e: FormEvent) { e.preventDefault(); if (!grocery.trim()) return; setGroceries((list) => [...list, { id: crypto.randomUUID(), title: grocery.trim(), amount: "", done: false }]); setGrocery(""); }
  const groceryList = <><div className={s.listRows}>{groceries.map((g) => <label className={`${s.groceryRow} ${g.done ? s.checked : ""}`} key={g.id}><input type="checkbox" checked={g.done} onChange={() => toggleGrocery(g.id)} /><span>{g.title}</span><small>{g.amount}</small></label>)}</div><form className={s.addLine} onSubmit={addGrocery}><Plus size={17} /><input aria-label="添加购物清单物品" placeholder="还需要买点什么？" value={grocery} onChange={(e) => setGrocery(e.target.value)} /><button aria-label="添加物品" type="submit">添加</button></form></>;

  return <div className={s.app}>
    {menu && <button className={s.menuScrim} aria-label="关闭导航" onClick={() => setMenu(false)} />}
    <aside className={`${s.sidebar} ${menu ? s.sidebarOpen : ""}`}>
      <button className={s.brand} onClick={() => go("today")}><Flower2 size={32} strokeWidth={1.6} /><span>有谱<small>DayWeave</small></span></button>
      <button className={s.householdSwitch} onClick={() => { setScope(scope === "family" ? "personal" : "family"); setFilter("所有人"); setView("today"); setMenu(false); }}><span className={s.houseIcon}>{scope === "family" ? <House size={19} /> : <Heart size={19} />}</span><span>{scope === "family" ? "林悦的家" : "我的个人空间"}<small>{scope === "family" ? "把日子过在一起" : "也要好好照顾自己"}</small></span><ChevronDown size={15} /></button>
      <nav className={s.nav} aria-label="主导航">{nav.filter((n) => scope === "family" || !["family", "lists"].includes(n.id)).map((n) => <button key={n.id} aria-current={view === n.id ? "page" : undefined} className={view === n.id ? s.navActive : ""} onClick={() => go(n.id)}><n.icon size={20} strokeWidth={1.7} /><span>{n.name}</span>{n.id === "tasks" && <small>{visible.filter((i) => i.kind === "task" && !i.done).length}</small>}</button>)}</nav>
      {scope === "family" && <section className={s.members}><p>在这个家里 <button aria-label="查看家庭成员" onClick={() => go("family")}><Plus size={16} /></button></p>{members.slice(0, 3).map((m, i) => <button key={m} onClick={() => { setFilter(filter === m ? "所有人" : m); setView("today"); setMenu(false); }} className={filter === m ? s.memberActive : ""}><span className={`${s.avatar} ${memberClass[m]}`}>{m === "我" ? "悦" : m.slice(-1)}</span><span>{m === "我" ? "林悦（我）" : m}</span><small>{["自己", "家人", "孩子"][i]}</small></button>)}</section>}
      <div className={s.sideBottom}><div className={s.note}><Leaf size={20} strokeWidth={1.5} /><p>大小事有人记得，<br />日子就能从容一点。</p></div><button onClick={() => setModal("help")}><CircleHelp size={18} />使用帮助<span>↗</span></button><button onClick={() => setModal("settings")}><Settings2 size={18} />偏好设置</button><div className={s.profile}><span className={`${s.avatar} ${s.sage}`}>悦</span><span>林悦<small>给生活留一点余地</small></span></div></div>
    </aside>

    <main className={s.main}>
      <header className={s.topbar}><div><button className={s.mobileMenu} aria-label="打开导航" onClick={() => setMenu(true)}><Menu size={23} /></button><span>{scope === "family" ? "林悦的家" : "个人空间"}</span><span className={s.slash}>/</span><strong>{title}</strong></div><div><span className={s.demo}>体验原型 · 演示数据</span><button className={s.iconButton} aria-label="查看提醒" onClick={() => setModal("notifications")}><Bell size={20} /><i /></button><span className={`${s.avatar} ${s.sage}`}>悦</span></div></header>
      <div className={s.content}>
        <section className={s.heading}><div><p>{displayDate(date)}</p><h1>{view === "today" ? "早上好，林悦" : title}<span>{view === "today" ? <Sun size={31} strokeWidth={1.3} /> : null}</span></h1><p>{view === "today" ? "把琐碎交给有谱，把时间留给在意的人。" : ({ calendar: "工作、生活和家人的安排，在这里碰个面。", tasks: "不用把每件事都装在脑子里。", lists: "想到就记下来，家人一起慢慢完成。", family: "每个人的小日子，组成我们的大生活。" } as Record<string, string>)[view]}</p></div><button className={s.primary} onClick={() => beginDraft()}><Plus size={18} />记一件事</button></section>
        <div className={s.columns}><div className={s.center}>
          {view === "today" && <section className={s.greeting}><div><span><Flower2 size={16} /> 小谱的今日小笺</span><h2>{scope === "family" ? <>今天，留些时间<br />一起好好生活。</> : <>忙碌之外，<br />也别忘了自己。</>}</h2><p>今天有 {agenda.filter((i) => !i.done).length} 项安排。{conflict ? "下午的小冲突，我帮你留意到了。" : "每一件小事，都可以慢慢来。"}</p><button onClick={() => conflict ? setModal("replan") : setView("calendar")}>{conflict ? "看看需要调整的安排" : "看看今天的安排"}<ChevronRight size={16} /></button></div><div className={s.heroArt} aria-hidden="true"><span className={s.sunDisc} /><div className={s.daySheet}><small>{atNoon(date).toLocaleDateString("en-US", { weekday: "long" }).toUpperCase()}</small><strong>{atNoon(date).getDate()}</strong><span>一起，把日子过好</span><Flower2 size={27} strokeWidth={1.3} /></div><div className={s.artLeaf}><Leaf size={39} strokeWidth={1.2} /></div></div></section>}
          {(view === "today" || view === "calendar") && <section className={s.agenda}><div className={s.sectionHeading}><h2>这一天的安排 <span>{agenda.length}</span></h2><div><button aria-label="上一周" onClick={() => setDate(addDays(date, -7))}><ChevronLeft size={17} /></button><button onClick={() => setDate("2026-11-22")}>演示今日</button><button aria-label="下一周" onClick={() => setDate(addDays(date, 7))}><ChevronRight size={17} /></button></div></div><div className={s.week}>{Array.from({ length: 7 }, (_, i) => { const d = addDays(weekStart, i); return <button key={d} className={d === date ? s.selectedDay : ""} aria-pressed={d === date} onClick={() => setDate(d)}><small>周{dayNames[i]}</small><strong>{atNoon(d).getDate()}</strong><i className={items.some((item) => item.date === d && item.time) ? s.hasEvent : ""} /></button>; })}</div><div className={s.filters}>{(["所有人", ...members] as const).filter((m) => scope === "family" || ["所有人", "我"].includes(m)).map((m) => <button key={m} aria-pressed={filter === m} className={filter === m ? s.filterActive : ""} onClick={() => setFilter(m)}>{m !== "所有人" && <i className={memberClass[m]} />}{m}</button>)}</div>
          {agenda.length ? <div className={s.timeline}>{agenda.map((i) => <article className={`${s.event} ${i.done ? s.eventDone : ""}`} key={i.id}><div className={s.eventTime}>{i.time}<small>{i.duration} 分钟</small></div><div className={`${s.eventBody} ${memberClass[i.member]}`}><div><span className={s.eventCategory}>{i.category}{i.kind === "task" ? " · 可灵活安排" : ""}</span><h3>{i.title}</h3><span className={s.eventOwner}><Users size={12} />{i.member === "我" ? "林悦" : i.member}</span></div><button aria-label={`${i.done ? "恢复" : "完成"}${i.title}`} aria-pressed={i.done} onClick={() => toggleItem(i.id)} className={i.done ? s.doneButton : s.completeButton}>{i.done ? <CheckCheck size={18} /> : <Check size={17} />}</button></div></article>)}</div> : <div className={s.empty}><CalendarDays size={30} /><h3>这一天，还留着空白</h3><p>空下来也很好，或为自己安排一件小事。</p><button onClick={() => beginDraft()}>添加安排</button></div>}</section>}
          {view === "tasks" && <section className={s.panel}><div className={s.sectionHeading}><h2>把事情一件件放下</h2><button onClick={() => setShowDone(!showDone)}>{showDone ? "查看未完成" : `已完成 ${doneCount}`}</button></div>{tasks.length ? tasks.map((i) => <label className={`${s.taskRow} ${i.done ? s.checked : ""}`} key={i.id}><input type="checkbox" checked={i.done} onChange={() => toggleItem(i.id)} /><span>{i.title}<small>{i.date} · {i.category}</small></span><span className={`${s.avatar} ${memberClass[i.member]}`}>{i.member.slice(-1)}</span></label>) : <div className={s.empty}><CheckCheck size={28} /><p>这里暂时没有事项。</p></div>}<button className={s.textAction} onClick={() => { beginDraft(); setDraft((d) => d ? { ...d, kind: "task" } : d); }}><Plus size={17} />添加待办</button></section>}
          {view === "lists" && <section className={s.panel}><div className={s.sectionHeading}><h2><ShoppingBasket size={21} /> 周末采购清单</h2><span>{groceries.filter((g) => g.done).length} / {groceries.length}</span></div><p className={s.caption}>全家共享 · 下次去超市时，一起带回家</p>{groceryList}</section>}
          {view === "family" && <section className={s.panel}><div className={s.sectionHeading}><h2>我们的小家庭</h2><span>3 位成员 · 演示家庭</span></div><div className={s.familyGrid}>{members.slice(0, 3).map((m) => <button key={m} onClick={() => { setFilter(m); setView("today"); }}><span className={`${s.bigAvatar} ${memberClass[m]}`}>{m === "我" ? "悦" : m.slice(-1)}</span><strong>{m === "我" ? "林悦" : m}</strong><small>{items.filter((i) => i.member === m && !i.done).length} 件待完成的小事</small><span>看看 TA 的安排 <ChevronRight size={14} /></span></button>)}</div><p className={s.caption}>这个原型展示成员视角；真实邀请和权限将在后续接入。</p></section>}
          <section className={s.composer}><div className={s.composerHeading}><span><span className={s.assistantMark}><Sparkles size={15} /></span>小谱在这里</span><small>说说你想安排的事</small></div><form onSubmit={(e) => { e.preventDefault(); if (input.trim()) beginDraft(input.trim()); }}><label className={s.srOnly} htmlFor="life-input">告诉小谱你的安排</label><textarea id="life-input" rows={2} value={input} onChange={(e) => setInput(e.target.value)} placeholder="明天下午 5 点提醒我买鲜花，顺便给妈妈打个电话…" /><div><span className={s.caption}>体验模式 · 时间和内容由你确认后添加</span><button aria-label="整理为待确认事项" disabled={!input.trim()} type="submit"><ArrowUp size={19} /></button></div></form><div className={s.suggestions}>{["明天晚上7点和家人散步", "周末给自己留点时间", "提醒我给阳台的花浇水"].map((text) => <button key={text} onClick={() => setInput(text)}>{text}</button>)}</div></section>
        </div>
        <aside className={s.rightColumn}>{conflict && <section className={s.conflict}><span className={s.eyebrow}><Clock3 size={16} />有件小事，想和你确认</span><h3>下午 4 点，好像有点忙</h3><p>绘画课和食材采购撞在一起了。把采购放到 5 点，怎么样？</p><button onClick={() => setModal("replan")}>查看调整建议<ChevronRight size={16} /></button></section>}
          <section className={s.panel}><div className={s.sectionHeading}><h2>记得这些小事</h2><button aria-label="添加待办" onClick={() => { beginDraft(); setDraft((d) => d ? { ...d, kind: "task" } : d); }}><Plus size={18} /></button></div><div className={s.taskTabs}><button className={!showDone ? s.tabActive : ""} onClick={() => setShowDone(false)}>待完成 <small>{visible.filter((i) => i.kind === "task" && !i.done).length}</small></button><button className={showDone ? s.tabActive : ""} onClick={() => setShowDone(true)}>已完成 {doneCount}</button></div>{tasks.slice(0, 4).map((i) => <label className={`${s.taskRow} ${i.done ? s.checked : ""}`} key={i.id}><input type="checkbox" checked={i.done} onChange={() => toggleItem(i.id)} /><span>{i.title}<small>{i.category}</small></span><span className={`${s.miniAvatar} ${memberClass[i.member]}`}>{i.member === "我" ? "悦" : i.member.slice(-1)}</span></label>)}{!tasks.length && <p className={s.caption}>都处理好了，给自己一点掌声。</p>}<button className={s.textAction} onClick={() => go("tasks")}>查看全部待办<ChevronRight size={15} /></button></section>
          {scope === "family" && view !== "lists" && <section className={s.panel}><div className={s.sectionHeading}><h2>下次去超市</h2><ShoppingBasket size={19} /></div>{groceryList}</section>}
          <div className={s.quietNote}><Heart size={17} strokeWidth={1.5} /><p>不必把每一天填满，<br />留白也是好好生活。</p></div>
        </aside></div>
        <footer className={s.footer}>有谱 DayWeave <span>生活有序，日子有趣。</span><small>演示状态仅保留在当前页面，刷新会恢复。</small></footer>
      </div>
    </main>
    {toast && <div className={s.toast} role="status"><Check size={18} />{toast}</div>}
    {draft && <Modal title={input ? "把这件事，安排妥当" : "记下一件生活小事"} close={() => setDraft(null)}><p className={s.caption}>请确认内容和时间。体验原型使用本地规则预填，尚未接入 AI。</p><form className={s.draftForm} onSubmit={saveDraft}><label>什么事<input autoFocus required value={draft.title} placeholder="例如：和家人一起散步" onChange={(e) => setDraft({ ...draft, title: e.target.value })} /></label><div><label>哪一天<input type="date" required value={draft.date} onChange={(e) => setDraft({ ...draft, date: e.target.value })} /></label><label>几点<input type="time" required value={draft.time} onChange={(e) => setDraft({ ...draft, time: e.target.value })} /></label></div><div><label>和谁有关<select value={draft.member} onChange={(e) => setDraft({ ...draft, member: e.target.value as Member })}>{(scope === "personal" ? ["我"] : members).map((m) => <option key={m}>{m}</option>)}</select></label><label>记为<select value={draft.kind} onChange={(e) => setDraft({ ...draft, kind: e.target.value as Draft["kind"] })}><option value="event">日程安排</option><option value="task">待办事项</option></select></label></div><p className={s.caption}>本次默认预留 30 分钟；多个事项请分开确认。原型不会发送实际提醒。</p>{draftError && <p role="alert">{draftError}</p>}<div className={s.dialogActions}><button type="button" onClick={() => setDraft(null)}>先不安排</button><button type="submit" className={s.primary}><Check size={17} />确认添加</button></div></form></Modal>}
    {modal === "replan" && <Modal title="挪一挪，下午就从容了" close={() => setModal(null)}><p className={s.caption}>保留绘画课，只调整可以灵活安排的采购。</p><div className={s.change}><small>采购本周的食材 · 11 月 22 日</small><div><del>16:00–17:00</del><ChevronRight size={18} /><strong>17:00–18:00</strong></div></div><p className={s.caption}>这是演示场景的调整预案，确认前不会改变安排。</p><div className={s.dialogActions}><button onClick={() => setModal(null)}>暂不调整</button><button className={s.primary} onClick={() => { setItems((list) => list.map((i) => i.id === "4" ? { ...i, time: "17:00" } : i)); setModal(null); setToast("采购已移到 17:00，其余安排保持原样。"); }}>确认调整</button></div></Modal>}
    {modal === "settings" && <Modal title="选一个舒服的生活视角" close={() => setModal(null)}><p className={s.caption}>个人空间只展示自己的事务；家庭空间可以一起查看家人的安排。</p><div className={s.preferenceChoices}>{(["personal", "family"] as const).map((mode) => <button key={mode} aria-pressed={scope === mode} onClick={() => { setScope(mode); setFilter("所有人"); setView("today"); setModal(null); }}>{mode === "personal" ? <Heart /> : <House />}<span>{mode === "personal" ? "我的个人空间" : "我们的家庭空间"}</span>{scope === mode && <Check size={17} />}</button>)}</div></Modal>}
    {modal === "notifications" && <Modal title="值得留意的事" close={() => setModal(null)}><div className={s.notification}><Clock3 size={22} /><div><h3>{conflict ? "下午有两项安排重叠" : "下午的时间冲突已经处理"}</h3><p>{conflict ? "绘画课和采购都在 16:00，查看建议后再确认调整。" : "采购安排到了 17:00，可以从容一点。"}</p></div></div><p className={s.caption}>以上为原型演示提醒，未连接外部日历或通知服务。</p></Modal>}
    {modal === "help" && <Modal title="从一件小事开始" close={() => setModal(null)}><div className={s.help}><p><MessageCircle size={20} />在小谱输入框写下安排，检查预填内容后确认。</p><p><CalendarDays size={20} />点击日期和家人，看看不同的生活视角。</p><p><Check size={20} />勾掉待办或购物物品，体验一起完成的轻松。</p></div><p className={s.caption}>此页面是独立交互原型。现有 /home 与后端接口继续保留。</p></Modal>}
  </div>;
}
