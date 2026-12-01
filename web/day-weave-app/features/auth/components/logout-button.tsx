"use client";

import { useState } from "react";
import { LogOut } from "lucide-react";
import { toast } from "sonner";
import { logout } from "@/features/auth/api/auth-api";
import { Button } from "@/components/ui/button";
import { requestErrorMessage } from "@/lib/api/request-error-message";

export default function LogoutButton() {
  const [pending, setPending] = useState(false);

  async function handleLogout() {
    if (pending) return;
    setPending(true);
    try {
      await logout();
      window.location.replace("/login");
    } catch (cause) {
      toast.error(requestErrorMessage(cause));
      setPending(false);
    }
  }

  return (
    <Button
      type="button"
      variant="ghost"
      size="icon"
      aria-label="退出登录"
      title="退出登录"
      disabled={pending}
      onClick={handleLogout}
    >
      <LogOut aria-hidden="true" />
    </Button>
  );
}
