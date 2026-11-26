import "server-only";

import { cookies } from "next/headers";

const sessionCookie = "dayweave_session";
const cookieOptions = { httpOnly: true, secure: process.env.NODE_ENV === "production", sameSite: "lax", path: "/" } as const;

export async function setSessionCookie(token: string, expiresAt: string): Promise<void> {
  (await cookies()).set(sessionCookie, token, { ...cookieOptions, expires: new Date(expiresAt) });
}

export async function getSessionToken(): Promise<string | null> {
  return (await cookies()).get(sessionCookie)?.value ?? null;
}

export async function clearSessionCookie(): Promise<void> {
  (await cookies()).set(sessionCookie, "", { ...cookieOptions, maxAge: 0 });
}
