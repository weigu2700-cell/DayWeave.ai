import { Suspense, type ReactNode } from "react";
import WorkspaceShell from "@/app/(workspace)/_components/workspace-shell";
import { redirect } from "next/navigation";
import { getCurrentUserResult } from "@/features/auth/server/current-user";
import { canUseChat } from "@/features/chat/server/chat-access";

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <Suspense fallback={<div className="p-6 text-sm text-muted-foreground">加载中…</div>}>
      <WorkspaceContent>{children}</WorkspaceContent>
    </Suspense>
  );
}

async function WorkspaceContent({ children }: { children: ReactNode }) {
  const result = await getCurrentUserResult();

  if (!result.ok) {
    return (
      <main className="flex min-h-screen w-full items-center justify-center p-6">
        <div className="text-center">
          <h1 className="text-lg font-medium">服务异常</h1>
          <p className="mt-2 text-sm text-muted-foreground">暂时无法连接服务，请稍后重试。</p>
        </div>
      </main>
    );
  }

  if (!result.user) redirect("/login");
  return <WorkspaceShell user={result.user} chatEnabled={canUseChat()}>{children}</WorkspaceShell>;
}
