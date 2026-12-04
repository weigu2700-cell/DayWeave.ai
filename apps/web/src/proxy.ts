import { type NextRequest, NextResponse } from "next/server";

export function proxy(request: NextRequest) {
  if (request.cookies.get("dayweave_session")?.value) {
    // The workspace checks the session. This redirect only restores its entry point.
    const response = NextResponse.redirect(new URL("/home", request.url));
    response.headers.set("Cache-Control", "private, no-store");
    response.headers.set("Vary", "Cookie");
    return response;
  }
  return NextResponse.next();
}

export const config = { matcher: "/" };
