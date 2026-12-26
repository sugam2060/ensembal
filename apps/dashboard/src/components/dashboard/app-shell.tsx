import type { ReactNode } from "react";

import { MobileNav } from "@/components/dashboard/mobile-nav";
import { SidebarContent } from "@/components/dashboard/sidebar-content";
import type { Account } from "@/types/account/account";
import type { MenuUser } from "@/types/auth/menu-user";

type Props = { account: Account; user: MenuUser; children: ReactNode };

export function AppShell({ account, user, children }: Props) {
  return (
    <div className="flex min-h-dvh flex-col bg-sidebar md:flex-row">
      <aside className="hidden w-60 shrink-0 md:sticky md:top-0 md:block md:h-dvh">
        <SidebarContent account={account} user={user} />
      </aside>
      <MobileNav account={account} user={user} />
      {/* The content sits on its own inset surface, beside the quieter sidebar. */}
      <main className="min-w-0 flex-1 border bg-background md:my-2 md:mr-2 md:rounded-lg">
        {children}
      </main>
    </div>
  );
}
