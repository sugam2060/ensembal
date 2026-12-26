"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { LuCheck, LuChevronsUpDown, LuPlus } from "react-icons/lu";

import { LogoMark } from "@/components/shared/logo";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { SidebarMenu, SidebarMenuButton, SidebarMenuItem } from "@/components/ui/sidebar";
import { getJson } from "@/lib/query/get-json";
import { queryKeys } from "@/lib/query/keys";
import { accountListSchema, type Account } from "@/types/account/account";

export function AccountSwitcher({ current }: { current: Account }) {
  const { data: accounts = [current] } = useQuery({
    queryKey: queryKeys.accounts,
    queryFn: () => getJson("/v1/tenants", accountListSchema),
  });
  return (
    <SidebarMenu>
      <SidebarMenuItem>
        <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <SidebarMenuButton size="lg" title={current.name} className="font-semibold">
          {/* As wide as the collapsed rail, so the mark stays centred. */}
          <span className="flex size-8 shrink-0 items-center justify-center">
            <LogoMark className="size-6!" />
          </span>
          <span className="truncate">{current.name}</span>
          <LuChevronsUpDown className="ml-auto text-muted-foreground" aria-hidden="true" />
        </SidebarMenuButton>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-56">
        {accounts.map((account) => (
          <DropdownMenuItem key={account.id} asChild>
            <Link href={`/accounts/${account.id}`}>
              <span className="truncate">{account.name}</span>
              {account.id === current.id && <LuCheck className="ml-auto" aria-hidden="true" />}
            </Link>
          </DropdownMenuItem>
        ))}
        <DropdownMenuSeparator />
        <DropdownMenuItem asChild>
          <Link href="/accounts/new">
            <LuPlus aria-hidden="true" />
            Create account
          </Link>
        </DropdownMenuItem>
      </DropdownMenuContent>
        </DropdownMenu>
      </SidebarMenuItem>
    </SidebarMenu>
  );
}
