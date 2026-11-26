import Link from "next/link";
import { ArrowRight } from "lucide-react";

const sections = [
  {
    id: "inbox",
    title: "为什么刚创建的任务不在当日安排里？",
    text: "创建任务只会把它加入任务清单。未排程的任务显示在工作台的「待安排」中。选择「安排」、指定日期和时间窗口并确认后，任务才会以时间块的形式出现在对应日期的日历里。",
  },
  {
    id: "schedule",
    title: "怎样给任务找一段空闲时间？",
    text: "填写预计时长，可以再设置最早开始时间和截止时间。安排时，有谱在所选窗口内查找足够长的连续空闲时段，并检查任务的硬约束。若窗口已满，可选择其他日期或扩大时间窗口再试。",
  },
  {
    id: "events",
    title: "什么时候应该创建日历事件？",
    text: "时间已经约好的会议、就诊或家长会，适合直接建为日历事件，填写开始和结束时间。要在空闲时段完成的事情，适合先建任务，再安排时间。周视图和日视图会同时展示两种安排。",
  },
  {
    id: "reschedule",
    title: "改了截止时间，原来的安排怎么办？",
    text: "在任务详情中编辑并保存。若新的时长或硬约束让原排程失效，有谱会提示你重新安排。要移动尚未开始的时间块，可从排程详情调整开始时间；调整会保留原时长并重新检查冲突。取消排程后，仍待处理或进行中的任务可以再安排。",
  },
];
export default function ProductGuide() {
  return (
    <main id="public-main" className="dw-public-main dw-guide">
      <header>
        <Link href="/">有谱 DayWeave</Link>
        <h1>任务排程使用指南</h1>
        <p>从第一次记下待办，到调整日历里的时间块。</p>
      </header>
      <div className="dw-guide-body">
        <nav aria-label="指南目录">
          {sections.map((s) => (
            <a key={s.id} href={`#${s.id}`}>
              {s.title}
            </a>
          ))}
        </nav>
        <article>
          {sections.map((s) => (
            <section key={s.id} id={s.id}>
              <h2>{s.title}</h2>
              <p>{s.text}</p>
            </section>
          ))}
          <Link className="dw-public-primary" href="/home">
            进入工作台 <ArrowRight size={17} />
          </Link>
        </article>
      </div>
    </main>
  );
}
