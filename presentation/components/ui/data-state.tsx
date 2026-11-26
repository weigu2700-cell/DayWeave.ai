import { Button } from "@/presentation/components/ui/button";
import { Skeleton } from "@/presentation/components/ui/skeleton";

export default function DataState({
  loading,
  error,
  empty,
  emptyText,
  onRetry,
}: {
  loading?: boolean;
  error?: string;
  empty?: boolean;
  emptyText?: string;
  onRetry?: () => void;
}) {
  if (loading)
    return (
      <div role="status" aria-label="正在加载" className="space-y-2 py-3">
        <Skeleton className="dw-glass-skeleton h-4 w-2/3" />
        <Skeleton className="dw-glass-skeleton h-4 w-1/3" />
        <span className="sr-only">正在加载…</span>
      </div>
    );
  if (error)
    return (
      <div role="alert" className="flex flex-wrap items-center gap-3 py-3 text-sm text-red-700">
        {error}
        {onRetry && (
          <Button type="button" variant="secondary" size="sm" onClick={onRetry}>
            重试
          </Button>
        )}
      </div>
    );
  if (empty)
    return <p className="dw-glass-inset rounded-2xl px-4 py-6 text-center text-sm text-zinc-600">{emptyText}</p>;
  return null;
}
