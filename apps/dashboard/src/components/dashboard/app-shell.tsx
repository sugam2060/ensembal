import type { ReactNode } from "react";

import { AppSidebar } from "@/components/dashboard/app-sidebar";
import { SidebarInset, SidebarProvider, SidebarTrigger } from "@/components/ui/sidebar";
import { TooltipProvider } from "@/components/ui/tooltip";
import type { Account } from "@/types/account/account";
import type { MenuUser } from "@/types/auth/menu-user";

type Props = { account: Account; user: MenuUser; defaultOpen: boolean; children: ReactNode };

export function AppShell({ account, user, defaultOpen, children }: Props) {
  return (
    <TooltipProvider>
      <SidebarProvider defaultOpen={defaultOpen}>
        <AppSidebar account={account} user={user} />
        <SidebarInset className="min-w-0">
          <div className="flex h-11 shrink-0 items-center border-b px-2">
            <SidebarTrigger title="Toggle sidebar (Ctrl+B)" />
          </div>
          {children}
        </SidebarInset>
      </SidebarProvider>
    </TooltipProvider>
  );
}
