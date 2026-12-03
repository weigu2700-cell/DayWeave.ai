import Link from "next/link";
import { ArrowRight, CalendarDays, Check, Circle, Clock3, ListChecks, MessageCircle, UsersRound, Wallet } from "lucide-react";
import { BrandMark } from "@/components/brand-mark";

const days = [["一", "9"], ["二", "10"], ["三", "11"], ["四", "12"], ["五", "13"], ["六", "14"], ["日", "15"]];

function WorkspacePreview() {
  return (
    <figure className="dw-preview-wrap" aria-label="有谱工作台示意，内容为示例">
      <div className="dw-preview">
        <div className="dw-preview-rail" aria-hidden="true">
          <span className="dw-preview-logo"><BrandMark /></span>
          <span className="dw-preview-nav-active"><CalendarDays size={17} /></span>
          <span><ListChecks size={17} /></span>
          <span><Clock3 size={17} /></span>
          <span><MessageCircle size={17} /></span>
        </div>
        <div className="dw-preview-app">
          <div className="dw-preview-top"><span>有谱 / 我的一天</span><span>工作台示例</span></div>
          <div className="dw-preview-content">
            <div className="dw-preview-heading"><div><small>12月12日 · 星期四</small><h2>我的一天</h2></div><span>＋ 添加任务</span></div>
            <div className="dw-preview-week"><div className="dw-preview-section-head"><strong>我的日程</strong><small>12月9日 – 12月15日</small></div>
              <div className="dw-preview-days">{days.map(([day, number]) => <div key={day} className={number === "12" ? "is-current" : ""}><small>{day}</small><strong>{number}</strong></div>)}</div>
            </div>
            <div className="dw-preview-grid">
              <div className="dw-preview-card"><div className="dw-preview-section-head"><strong>当日安排</strong><small>2 项</small></div>
                <div className="dw-preview-event"><time>09:00</time><span><strong>晨间例会</strong><small>日历事件 · 30 分钟</small></span></div>
                <div className="dw-preview-event is-task"><time>09:30</time><span><strong>整理本周计划</strong><small>任务安排 · 60 分钟</small></span></div>
              </div>
              <div className="dw-preview-card"><div className="dw-preview-section-head"><strong>待安排</strong><small>2 项</small></div>
                <div className="dw-preview-task"><Circle size={15} /> 阅读项目资料 <small>45 分钟</small></div>
                <div className="dw-preview-task"><Circle size={15} /> 整理会议记录 <small>30 分钟</small></div>
              </div>
            </div>
          </div>
        </div>
      </div>
      <figcaption>工作台示意 · 任务与日程，一目了然</figcaption>
    </figure>
  );
}

export default function ProductHome() {
  return (
    <main id="public-main" className="dw-public-main dw-marketing-home">
      <section className="dw-hero">
        <span className="dw-hero-eyebrow">让每件事都有安排</span>
        <h1>把待办，<br />安排进生活。</h1>
        <p>有谱把任务和日历放在一起。记下要做的事，为它找到一段空闲时间，安心做好眼前的事。</p>
        <div className="dw-hero-actions"><Link className="dw-public-primary" href="/home">进入工作台 <ArrowRight size={16} aria-hidden="true" /></Link><Link className="dw-hero-secondary" href="/guide">了解如何使用 <ArrowRight size={15} aria-hidden="true" /></Link></div>
        <p className="dw-hero-note">任务清单 · 日历日程 · 手动排程</p>
      </section>
      <WorkspacePreview />
      <section className="dw-features" aria-labelledby="features-title">
        <div className="dw-features-intro"><span>有谱如何帮助你</span><h2 id="features-title">从记下来，<br />到安排好。</h2><p>不必在任务清单和日历之间来回切换。每件事从记录到安排，都有清楚的位置。</p></div>
        <div className="dw-feature-list">
          <article><ListChecks size={19} aria-hidden="true" /><div><h3>先记下，不用急着安排</h3><p>记录待办、预计时长与优先级；还没确定时间的任务会留在待安排里。</p></div><span>01</span></article>
          <article><CalendarDays size={19} aria-hidden="true" /><div><h3>为任务找到空闲时间</h3><p>选择日期和时间窗口，有谱会检查已有事件与时间块，寻找可用时段。</p></div><span>02</span></article>
          <article><Check size={19} aria-hidden="true" /><div><h3>一天的安排，清楚可见</h3><p>在日历中查看任务与固定事件，调整时间块，完成后更新任务状态。</p></div><span>03</span></article>
        </div>
      </section>
      <section className="dw-future" aria-labelledby="future-title">
        <div><span>正在探索</span><h2 id="future-title">生活的其他部分，<br />也可以更有谱。</h2><p>我们在探索家庭协作和生活记账。先看看未来可能的样子。</p></div>
        <div className="dw-future-cards">
          <Link href="/preview/family"><UsersRound size={20} aria-hidden="true" /><span><strong>家庭空间</strong><small>一起查看成员与共同事项</small></span><ArrowRight size={16} aria-hidden="true" /></Link>
          <Link href="/preview/finance"><Wallet size={20} aria-hidden="true" /><span><strong>生活记账</strong><small>整理每一笔生活收支</small></span><ArrowRight size={16} aria-hidden="true" /></Link>
        </div>
        <p className="dw-future-note">功能预览使用示例数据，可直接体验页面交互。</p>
      </section>
      <section className="dw-final-cta"><span>把空间留给重要的事</span><h2>让今天更有谱。</h2><p>从记下第一件事开始。</p><Link className="dw-public-primary" href="/home">进入工作台 <ArrowRight size={16} aria-hidden="true" /></Link></section>
      <footer className="dw-public-footer"><div><strong>有谱</strong> <span>DayWeave</span><p>让事情和时间，都有自己的位置。</p></div><nav aria-label="页脚导航"><Link href="/guide">使用指南</Link><Link href="/login">登录</Link></nav></footer>
    </main>
  );
}
