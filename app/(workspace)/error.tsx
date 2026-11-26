"use client";

import { Button } from "@/presentation/components/ui/button";

export default function WorkspaceError({ reset }: { error: Error; reset: () => void }) {
  return (
    <main className="flex min-h-screen w-full items-center justify-center p-6">
      <div className="text-center">
        <h1 className="text-lg font-medium">服务异常</h1>
        <p className="mt-2 text-sm text-muted-foreground">暂时无法连接服务，请稍后重试。</p>
        <Button className="mt-4" onClick={reset}>
          重试
        </Button>
      </div>
    </main>
  );
}
