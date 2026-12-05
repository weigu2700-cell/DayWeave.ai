import { Suspense } from "react";
import { redirect } from "next/navigation";
import LoginView from "@/features/auth/components/login-view";
import { getCurrentUserResult } from "@/features/auth/server/current-user";

export const metadata = { title: "登录" };

async function LoginContent() {
  const result = await getCurrentUserResult();
  if (result.ok && result.user) redirect("/home");
  return <LoginView />;
}

export default function LoginPage() {
  return <Suspense fallback={<div className="p-6 text-sm text-muted-foreground">加载中…</div>}><LoginContent /></Suspense>;
}
