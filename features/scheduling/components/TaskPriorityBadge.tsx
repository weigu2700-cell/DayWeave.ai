import { ArrowDown, CircleHelp, Flag, Minus } from "lucide-react";

const priorities = new Map([
  [1, { label: "低优先级", Icon: ArrowDown }],
  [2, { label: "普通优先级", Icon: Minus }],
  [3, { label: "高优先级", Icon: Flag }],
]);

export default function TaskPriorityBadge({ priority }: { priority: number }) {
  const { label, Icon } = priorities.get(priority) ?? { label: "未知优先级", Icon: CircleHelp };

  return (
    <span
      className="dw-task-priority inline-flex shrink-0 items-center gap-1 rounded-full px-2 text-xs font-medium leading-5"
      data-priority={priority}
    >
      <Icon className="size-3" aria-hidden="true" />
      {label}
    </span>
  );
}
