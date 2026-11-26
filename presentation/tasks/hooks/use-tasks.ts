"use client";

import { useEffect, useState } from "react";
import { useBusinessRevision } from "@/presentation/hooks/planning-refresh";
import { getListTasks } from "@/data-access/tasks/tasks-api";
import type { TaskListItem } from "@/data-access/tasks/types";

export function useTasks() {
  const revision = useBusinessRevision();
  const [data, setData] = useState<{ key: string; tasks?: TaskListItem[]; error?: string }>();
  const [retry, setRetry] = useState(0);
  const key = revision + ":" + retry;
  useEffect(() => {
    let active = true;
    void getListTasks()
      .then((tasks) => {
        if (active) setData({ key, tasks });
      })
      .catch(() => {
        if (active) setData({ key, error: "任务加载失败" });
      });
    return () => {
      active = false;
    };
  }, [key]);

  return {
    tasks: data?.tasks ?? [],
    hasData: !!data?.tasks,
    loading: !data || (!!data.error && data.key !== key),
    error: data?.key === key ? data.error : undefined,
    reload: () => setRetry((value) => value + 1),
  };
}
