"use client";

import { useEffect, useState } from "react";
const eventName = "dayweave:business-changed";

export function notifyBusinessChanged() {
  window.dispatchEvent(new Event(eventName));
}

export function useBusinessRevision() {
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const changed = () => setRevision((value) => value + 1);
    window.addEventListener(eventName, changed);
    return () => window.removeEventListener(eventName, changed);
  }, []);
  return revision;
}
