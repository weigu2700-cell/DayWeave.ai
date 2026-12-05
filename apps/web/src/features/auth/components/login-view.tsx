"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { ArrowRight } from "lucide-react";
import "./login.css";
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
    <main className="planner-login">
      <div className="login-form-panel">
        <Link href="/" className="login-brand" aria-label="有谱首页">
          <span>
            <BrandMark />
          </span>
          有谱 DayWeave
        </Link>
        <div className="login-form-wrap">
          <h1>登录有谱</h1>
          <p>使用邮箱和密码进入你的工作台。</p>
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
              {pending ? "登录中…" : "登录"} <ArrowRight size={16} aria-hidden="true" />
            </Button>
          </form>
        </div>
      </div>
      <div className="login-art" aria-hidden="true" />
    </main>
  );
}
