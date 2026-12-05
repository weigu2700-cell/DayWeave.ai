import { ArrowUpRight, Clock3, Plus, Sun } from "lucide-react";
import type { AgendaItem } from "../types";

interface Props {
  item?: AgendaItem;
  active: boolean;
  timeRange?: string;
  hasItems: boolean;
  onDetail: (item: AgendaItem) => void;
  onAdd: () => void;
}

export function TodayFocus({ item, active, timeRange, hasItems, onDetail, onAdd }: Props) {
  return (
    <section className="today-focus" aria-labelledby="today-focus-title">
      <div className="today-focus-content">
        <p className="focus-status">
          <Sun size={16} aria-hidden="true" />
          {item ? (active ? "正在进行" : "接下来") : "今日安排"}
        </p>
        <h2 id="today-focus-title">{item?.title ?? (hasItems ? "今天没有后续安排" : "今天还没有安排")}</h2>
        {item && (
          <p className="focus-time">
            <Clock3 size={15} aria-hidden="true" />
            {timeRange}
            <span>·</span>
            {item.type === "task_block" ? "任务安排" : "固定日程"}
          </p>
        )}
        {item ? (
          <button type="button" onClick={() => onDetail(item)}>
            查看安排 <ArrowUpRight size={15} />
          </button>
        ) : (
          <button type="button" onClick={onAdd}>
            <Plus size={15} /> 添加日程
          </button>
        )}
      </div>
    </section>
  );
}
