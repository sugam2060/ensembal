import type { ReactNode } from "react";
import { LuMailCheck } from "react-icons/lu";

/** A finished state, such as "check your email". */
export function Notice({ children }: { children: ReactNode }) {
  return (
    <div role="status" className="flex gap-3 rounded-lg border bg-card p-4 text-sm">
      <LuMailCheck className="mt-0.5 size-4 shrink-0 text-success" aria-hidden="true" />
      <div>{children}</div>
    </div>
  );
}
