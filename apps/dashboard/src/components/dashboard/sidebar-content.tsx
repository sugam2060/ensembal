"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { LuLayoutGrid, LuUsers } from "react-icons/lu";

import { AccountSwitcher } from "@/components/dashboard/account-switcher";
import { UserMenu } from "@/components/dashboard/user-menu";
import { cn } from "@/lib/utils";
import type { Account } from "@/types/account/account";
import type { MenuUser } from "@/types/auth/menu-user";

type Props = { account: Account; user: MenuUser; onNavigate?: () => void };

export function SidebarContent({ account, user, onNavigate }: Props) {
  const path = usePathname();
  const base = `/accounts/${account.id}`;
  const links = [
    {
      label: "Workspaces",
      href: base,
      icon: LuLayoutGrid,
      active: path === base || path.startsWith(`${base}/workspaces`),
    },
    ...(account.role === "member"
      ? []
      : [
          {
            label: "Members",
            href: `${base}/members`,
            icon: LuUsers,
            active: path === `${base}/members`,
          },
        ]),
  ];
  return (
    <div className="flex h-full flex-col gap-4 p-2">
      <AccountSwitcher current={account} />
      <nav aria-label="Account" className="flex flex-col gap-0.5">
        {links.map(({ label, href, icon: Icon, active }) => (
          <Link
            key={href}
            href={href}
            {...(onNavigate ? { onClick: onNavigate } : {})}
            aria-current={active ? "page" : undefined}
            className={cn(
              "flex items-center gap-2 rounded-md px-2.5 py-1.5 text-sm text-muted-foreground transition-colors hover:bg-sidebar-accent hover:text-foreground",
              active && "bg-sidebar-accent font-medium text-foreground",
            )}
          >
            <Icon className="size-4" aria-hidden="true" />
            {label}
          </Link>
        ))}
      </nav>
      <UserMenu user={user}
        account={account}
        {...(onNavigate ? { onNavigate } : {})} className="mt-auto w-full" />
    </div>
  );
}
