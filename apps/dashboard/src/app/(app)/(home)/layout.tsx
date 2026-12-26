import type { ReactNode } from "react";

import { TopBar } from "@/components/dashboard/top-bar";
import { requireSession } from "@/lib/session";

export default async function HomeLayout({ children }: { children: ReactNode }) {
  const session = await requireSession();
  return (
    <>
      <TopBar user={{ name: session.user.name, image: session.user.image }} />
      <main className="mx-auto w-full max-w-xl space-y-4 px-4 py-12">{children}</main>
    </>
  );
}
