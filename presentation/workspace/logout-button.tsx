"use client";

import { useState } from "react";
import { LogOut } from "lucide-react";
import { toast } from "sonner";
import { logout } from "@/data-access/auth/logout";
import { Button } from "@/presentation/components/ui/button";
import { requestErrorMessage } from "@/presentation/shared/request-error-message";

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
