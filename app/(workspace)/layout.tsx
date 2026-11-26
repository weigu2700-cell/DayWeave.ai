import { Suspense, type ReactNode } from "react";
import WorkspaceShell from "@/presentation/workspace/workspace-shell";
import { redirect } from "next/navigation";
import { getCurrentUser } from "@/data-access/auth/current-user";

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <Suspense fallback={<div className="p-6 text-sm text-muted-foreground">加载中…</div>}>
      <WorkspaceContent>{children}</WorkspaceContent>
    </Suspense>
  );
}

async function WorkspaceContent({ children }: { children: ReactNode }) {
  const user = await getCurrentUser();
  if (!user) redirect("/login");
  return <WorkspaceShell user={user}>{children}</WorkspaceShell>;
}
