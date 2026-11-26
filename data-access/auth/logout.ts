import { postJSON } from "@/http/browser";

export function logout() {
  return postJSON<void>("/api/auth/logout");
}
