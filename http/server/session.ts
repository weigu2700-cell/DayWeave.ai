import 'server-only'
import {cookies} from "next/headers";

export async function setSessionCookie(token: string, expiresAt: string):Promise<void> {
  const cookieStore = await cookies()

  cookieStore.set("dayweave_session", token, {
	httpOnly: true,
	secure: process.env.NODE_ENV === "production",
	sameSite: "lax",
	path: "/",
	expires: new Date(expiresAt),
  });

}

export async function getSessionToken():Promise<string | null> {
  const cookieStore = await cookies()

  return cookieStore.get(
	"dayweave_session"
  )?.value ?? null
}