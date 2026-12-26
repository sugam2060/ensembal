import { useId } from "react";

import { cn } from "@/lib/utils";

/** An answer bubble with a check: only what passed gets said. Same drawing as app/icon.svg. */
export function LogoMark({ className }: { className?: string }) {
  const gradient = useId();
  return (
    <svg viewBox="0 0 32 32" className={cn("size-6 shrink-0", className)} aria-hidden="true">
      <defs>
        <linearGradient id={gradient} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#8a93ea" />
          <stop offset="1" stopColor="#4a53c0" />
        </linearGradient>
      </defs>
      <rect width="32" height="32" rx="8" fill={`url(#${gradient})`} />
      <path
        fill="#fff"
        d="M10 7.500h12a3.500 3.500 0 0 1 3.500 3.500v7.500A3.500 3.500 0 0 1 22 22h-6.200L10.500 26v-4.050A3.500 3.500 0 0 1 6.500 18.500V11A3.500 3.500 0 0 1 10 7.500z"
      />
      <path
        fill="none"
        stroke="#4f58c6"
        strokeWidth="2.600"
        strokeLinecap="round"
        strokeLinejoin="round"
        d="M11.700 14.800l3 3 5.800-6"
      />
    </svg>
  );
}

export function Logo({ className }: { className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2 text-sm font-semibold whitespace-nowrap", className)}>
      <LogoMark />
      Support platform
    </span>
  );
}
