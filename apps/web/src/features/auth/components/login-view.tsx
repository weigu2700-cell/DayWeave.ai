"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { login } from "@/features/auth/api/auth-api";
import { requestErrorMessage } from "@/lib/api/errors";
import Link from "next/link";
import { BrandMark } from "@/components/brand-mark";

export default function LoginView() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;

    setPending(true);
    setError("");

    try {
      await login(email, password);
      router.replace("/home");
      router.refresh();
    } catch (cause) {
      setError(requestErrorMessage(cause));
      setPending(false);
    }
  }

  return (
    <main className="flex min-h-dvh w-full items-center justify-center bg-muted p-6">
      <Card className="w-full max-w-md gap-8 rounded-3xl border-border bg-background p-8 shadow-none sm:p-10">
        <CardHeader className="gap-3 p-0">
          <Link href="/" className="mb-5 inline-flex w-fit items-center gap-3 text-base font-semibold" aria-label="有谱首页">
            <span className="grid size-10 place-items-center rounded-xl bg-foreground text-background"><BrandMark /></span>
            有谱 <span className="text-sm font-normal text-muted-foreground">DayWeave</span>
          </Link>
          <CardTitle className="text-2xl font-semibold">登录有谱</CardTitle>
          <CardDescription>使用邮箱和密码进入工作台。</CardDescription>
        </CardHeader>
        <CardContent className="p-0">
          <form onSubmit={handleSubmit} className="flex flex-col gap-5">
            <label className="flex flex-col gap-1.5 text-sm">
              邮箱
              <Input
                className="h-11 rounded-xl px-3"
                type="email"
                name="email"
                autoComplete="email"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
              />
            </label>
            <label className="flex flex-col gap-1.5 text-sm">
              密码
              <Input
                className="h-11 rounded-xl px-3"
                type="password"
                name="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
            </label>
            {error && (
              <p role="alert" className="text-sm text-destructive">
                {error}
              </p>
            )}
            <Button type="submit" className="h-11 rounded-xl" disabled={pending}>
              {pending ? "登录中…" : "登录"}
            </Button>
          </form>
        </CardContent>
      </Card>
    </main>
  );
}
