"use client";

import { createContext } from "react";

// The drawer uses the day selected on the home page as its optional context.
export const WorkspaceDateContext = createContext<(day: string) => void>(() => {});
