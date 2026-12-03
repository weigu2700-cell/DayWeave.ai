"use client";

import { CircleCheck, CircleX, Info, TriangleAlert, LoaderCircle, X } from "lucide-react";

import { Toaster as Sonner, type ToasterProps } from "sonner";
import { useTheme } from "next-themes";

const Toaster = ({ toastOptions, ...props }: ToasterProps) => {
  const { resolvedTheme } = useTheme();
  return (
    <Sonner
      theme={resolvedTheme === "dark" ? "dark" : "light"}
      position="top-right"
      offset={24}
      mobileOffset={{ top: 68, left: 12, right: 12 }}
      gap={10}
      visibleToasts={1}
      duration={3500}
      closeButton
      icons={{
        success: <CircleCheck className="size-5 text-foreground" />,
        error: <CircleX className="size-5 text-destructive" />,
        info: <Info className="size-5 text-foreground" />,
        warning: <TriangleAlert className="size-5 text-foreground" />,
        loading: <LoaderCircle className="size-5 animate-spin text-muted-foreground" />,
        close: <X className="size-4" />,
      }}
      {...props}
      toastOptions={{
        ...toastOptions,
        unstyled: true,

        classNames: {
          toast:
            "dw-glass-surface group pointer-events-auto isolate flex min-h-12 w-full items-center gap-2 overflow-hidden rounded-[18px] py-2.5 pl-3 pr-10",

          content: `
            flex min-w-0 flex-1 flex-col gap-1
          `,

          title: `
            text-sm font-medium
            leading-5 tracking-tight
            text-foreground
          `,

          description: `
            text-xs leading-relaxed
            text-muted-foreground
          `,

          icon: `
            flex size-6 shrink-0
            items-center justify-center
          `,

          closeButton: `
            absolute right-3 top-1/2
            -translate-y-1/2
            flex size-7 items-center justify-center

            dw-glass-ghost rounded-full
          `,

          actionButton: `
            dw-glass-primary shrink-0 rounded-full px-3 py-1.5
            text-xs font-medium
          `,

          cancelButton: `
            dw-glass-secondary shrink-0 rounded-full px-3 py-1.5
            text-xs font-medium
          `,

          ...toastOptions?.classNames,
        },
      }}
    />
  );
};

export { Toaster };
