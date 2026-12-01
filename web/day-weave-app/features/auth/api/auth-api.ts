import { postJSON } from "@/lib/api/client";
import type { PublicUser } from "../types";

export function login(email: string, password: string) {
  return postJSON<{ user: PublicUser }>("/api/auth/login", { email, password });
}

export function logout() {
  return postJSON<void>("/api/auth/logout");
}
