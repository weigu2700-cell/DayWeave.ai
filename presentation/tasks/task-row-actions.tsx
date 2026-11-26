import { CalendarPlus } from "lucide-react";
import { Button } from "@/presentation/components/ui/button";

interface Props {
  title: string;
  onClick: () => void;
}

export function TaskTitle({ title, onClick }: Props) {
  return (
    <button
      type="button"
      className="block max-w-full truncate text-left text-sm font-semibold hover:underline"
      onClick={onClick}
      aria-label={`任务详情：${title}`}
    >
      {title}
    </button>
  );
}

export function ScheduleTaskButton({ title, onClick }: Props) {
  return (
    <Button type="button" variant="secondary" size="sm" aria-label={`安排任务：${title}`} onClick={onClick}>
      <CalendarPlus aria-hidden="true" />
      安排
    </Button>
  );
}
