"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { LuCheck, LuChevronsUpDown, LuPlus } from "react-icons/lu";

import { LogoMark } from "@/components/shared/logo";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { getJson } from "@/lib/query/get-json";
import { queryKeys } from "@/lib/query/keys";
import { accountListSchema, type Account } from "@/types/account/account";

export function AccountSwitcher({ current }: { current: Account }) {
  const { data: accounts = [current] } = useQuery({
    queryKey: queryKeys.accounts,
    queryFn: () => getJson("/v1/tenants", accountListSchema),
  });
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" className="w-full justify-start gap-2 font-semibold">
          <LogoMark className="size-5" />
          <span className="truncate">{current.name}</span>
          <LuChevronsUpDown className="ml-auto text-muted-foreground" aria-hidden="true" />
        </Button>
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
  );
}
