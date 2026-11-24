
"use client";

import {
  CircleCheck,
  CircleX,
  Info,
  TriangleAlert,
  LoaderCircle,
  X,
} from "lucide-react";

import {
  Toaster as Sonner,
  type ToasterProps,
} from "sonner";

const Toaster = ({
  toastOptions,
  ...props
}: ToasterProps) => {
  return (
    <Sonner
      theme="light"
      position="top-right"
      offset={24}
      gap={10}
      visibleToasts={3}
      duration={3500}
      closeButton
      icons={{
        success: <CircleCheck className="size-5 text-emerald-600" />,
        error: <CircleX className="size-5 text-red-600" />,
        info: <Info className="size-5 text-blue-600" />,
        warning: <TriangleAlert className="size-5 text-amber-600" />,
        loading: <LoaderCircle className="size-5 animate-spin text-zinc-500" />,
        close: <X className="size-4" />,
      }}
      {...props}
      toastOptions={{
        ...toastOptions,
        unstyled: true,

        classNames: {
          toast: "dw-glass-surface group pointer-events-auto isolate flex min-h-16 w-full items-center gap-3 overflow-hidden rounded-2xl py-3.5 pl-4 pr-11",

          content: `
            flex min-w-0 flex-1 flex-col gap-1
          `,

          title: `
            text-sm font-medium
            leading-5 tracking-tight
            text-zinc-900
          `,

          description: `
            text-xs leading-relaxed
            text-zinc-500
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
