"use client";

import { useState } from "react";
import { ArrowDownRight, RotateCcw } from "lucide-react";

export function ScheduleSample() {
  const [scheduled, setScheduled] = useState(false);
  return (
    <section className="schedule-sample" aria-label="任务排程交互示例">
      <div className="sample-heading">
        <span className="sample-dot" aria-hidden="true" />
        日程示例
        <small>09:00 — 10:00</small>
      </div>
      <div className="sample-line">
        <time>09:00</time>
        <span>晨间例会</span>
        <small>30 分钟</small>
      </div>
      <div className="sample-line sample-free" aria-live="polite">
        <time>09:30</time>
        <span>{scheduled ? "阅读手记" : "空闲时段"}</span>
        <small>30 分钟</small>
      </div>
      <div className="sample-action">
        <span>{scheduled ? "已安排 · 阅读手记" : "待安排 · 阅读手记"}</span>
        <button type="button" onClick={() => setScheduled(!scheduled)}>
          {scheduled ? "重置示例" : "试着安排"}
          {scheduled ? <RotateCcw size={14} /> : <ArrowDownRight size={15} />}
        </button>
      </div>
    </section>
  );
}
