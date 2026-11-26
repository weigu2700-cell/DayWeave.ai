import Link from "next/link";
import { ArrowRight, CalendarDays, Check, Circle } from "lucide-react";

export default function ProductHome() {
  return (
    <main id="public-main" className="dw-public-main">
      <section className="dw-intro">
        <div>
          <h1>
            把待办，
            <br />
            安排进日历。
          </h1>
          <p>有谱 DayWeave 是个人任务管理与日历排程工具。记下要做的事，给出预计时长，再为它选一段真正空闲的时间。</p>
          <div className="dw-public-links">
            <Link className="dw-public-primary" href="/home">
              进入工作台 <ArrowRight size={17} />
            </Link>
            <Link href="/guide">了解如何排程</Link>
          </div>
        </div>
        <figure className="dw-day-example">
          <figcaption>
            <CalendarDays aria-hidden="true" /> 一天的排程示例
          </figcaption>
          <dl>
            <div>
              <dt>09:00</dt>
              <dd>
                <small>日历事件 · 30 分钟</small>晨间例会
              </dd>
            </div>
            <div>
              <dt>09:30</dt>
              <dd>
                <small>任务时间块 · 60 分钟</small>整理本周采购清单
              </dd>
            </div>
          </dl>
          <p>
            <Check size={16} aria-hidden="true" /> 任务排在例会结束后的空闲时段
          </p>
        </figure>
      </section>
      <section className="dw-public-explain" aria-labelledby="where">
        <h2 id="where">在有谱里，事情放在哪里？</h2>
        <dl>
          <div>
            <dt>
              <Circle size={15} /> 待安排
            </dt>
            <dd>先记录还没定时间的任务。今天创建的任务会进入清单，安排到今天后才会出现在当日安排中。</dd>
          </div>
          <div>
            <dt>
              <CalendarDays size={16} /> 日历
            </dt>
            <dd>约定好时间的事情可以直接建为事件。安排任务时，有谱会避开已有事件和已占用的任务时间块。</dd>
          </div>
        </dl>
        <Link href="/guide#reschedule">
          查看修改任务后的排程规则 <ArrowRight size={16} />
        </Link>
      </section>
    </main>
  );
}
