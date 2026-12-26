import type { ReactNode } from "react";

import { Logo } from "@/components/shared/logo";

export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <main className="relative flex min-h-dvh flex-col items-center justify-center overflow-hidden px-4 py-16">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-48 h-96 w-[40rem] rounded-full bg-primary/15 blur-3xl"
      />
      <Logo className="mb-10" />
      {children}
    </main>
  );
}
