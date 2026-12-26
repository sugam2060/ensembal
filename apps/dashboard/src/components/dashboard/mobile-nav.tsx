"use client";

import { useState } from "react";
import { LuMenu } from "react-icons/lu";

import { SidebarContent } from "@/components/dashboard/sidebar-content";
import { Logo } from "@/components/shared/logo";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import type { Account } from "@/types/account/account";

export function MobileNav({ account, email }: { account: Account; email: string }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="flex items-center gap-2 px-2 py-2 md:hidden">
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetTrigger asChild>
          <Button variant="ghost" size="icon" aria-label="Open menu">
            <LuMenu aria-hidden="true" />
          </Button>
        </SheetTrigger>
        {/* Top padding keeps the close button clear of the account switcher. */}
        <SheetContent side="left" className="w-64 bg-sidebar p-0 pt-12" aria-describedby={undefined}>
          <SheetTitle className="sr-only">Menu</SheetTitle>
          <SidebarContent account={account} email={email} onNavigate={() => setOpen(false)} />
        </SheetContent>
      </Sheet>
      <Logo />
    </div>
  );
}
