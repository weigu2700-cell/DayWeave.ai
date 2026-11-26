import { postJSON } from "@/http/browser";
import type { PublicUser } from "./types";

export function login(email: string, password: string) {
  return postJSON<{ user: PublicUser }>("/api/auth/login", { email, password });
}
