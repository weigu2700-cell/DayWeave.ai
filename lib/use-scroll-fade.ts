"use client";

import { useEffect, useRef, useState } from "react";

const FADE = "1rem";

function getMask(fadeTop: boolean, fadeBottom: boolean): string {
  if (fadeTop && fadeBottom) {
    return `linear-gradient(to bottom, transparent, #000 ${FADE}, #000 calc(100% - ${FADE}), transparent)`;
  }
  if (fadeTop) {
    return `linear-gradient(to bottom, transparent, #000 ${FADE}, #000)`;
  }
  if (fadeBottom) {
    return `linear-gradient(to bottom, #000, #000 calc(100% - ${FADE}), transparent)`;
  }
  return "none";
}

export function useScrollFade<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [mask, setMask] = useState("none");

  useEffect(() => {
    const el = ref.current;
    if (!el) return;

    function update() {
      if (!el) return;
      const { scrollTop, scrollHeight, clientHeight } = el;
      setMask(
        getMask(
          scrollTop > 1,
          scrollTop + clientHeight < scrollHeight - 1,
        ),
      );
    }

    update();
    el.addEventListener("scroll", update, { passive: true });
    const observer = new ResizeObserver(update);
    observer.observe(el);

    return () => {
      el.removeEventListener("scroll", update);
      observer.disconnect();
    };
  }, []);

  return {
    ref,
    style: { maskImage: mask, WebkitMaskImage: mask } as const,
  };
}
