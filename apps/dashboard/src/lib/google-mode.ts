import "server-only";

import type { GoogleMode } from "@/types/auth/google";

import { googleEnabled } from "./auth";

export function googleMode(): GoogleMode {
  if (googleEnabled) return "on";
  return process.env.NODE_ENV === "production" ? "off" : "setup";
}
