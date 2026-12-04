"use client";

import { useRef, useState } from "react";

/** Let Base UI finish its exit transition before a parent removes the dialog. */
export function useDialogExit(onClose: () => void) {
  const [open, setOpen] = useState(true);
  const completion = useRef<(() => void) | null>(null);

  function close(after = onClose) {
    if (completion.current) return;
    completion.current = after;
    setOpen(false);
  }

  function onOpenChangeComplete(isOpen: boolean) {
    if (isOpen) return;
    const after = completion.current;
    completion.current = null;
    after?.();
  }

  return { open, close, onOpenChangeComplete };
}
