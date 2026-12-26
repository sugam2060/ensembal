"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { LuCoins, LuFlaskConical, LuLayoutGrid, LuUsers } from "react-icons/lu";

import { AccountSwitcher } from "@/components/dashboard/account-switcher";
import { UserMenu } from "@/components/dashboard/user-menu";
import { UserAvatar } from "@/components/shared/user-avatar";
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarRail,
  useSidebar,
} from "@/components/ui/sidebar";
import type { Account } from "@/types/account/account";
import type { MenuUser } from "@/types/auth/menu-user";

export function AppSidebar({ account, user }: { account: Account; user: MenuUser }) {
  const path = usePathname();
  const { setOpenMobile } = useSidebar();
  const closeOnMobile = () => setOpenMobile(false);
  const base = `/accounts/${account.id}`;
  const links = [
    {
      label: "Assistants",
      href: base,
      icon: LuLayoutGrid,
      active: path === base || path.startsWith(`${base}/workspaces`),
    },
    {
      label: "Evals",
      href: `${base}/evals`,
      icon: LuFlaskConical,
      active: path.startsWith(`${base}/evals`),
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
          {
            label: "Credits",
            href: `${base}/credits`,
            icon: LuCoins,
            active: path === `${base}/credits`,
          },
        ]),
  ];
  return (
    <Sidebar collapsible="icon" variant="inset">
      <SidebarHeader>
        <AccountSwitcher current={account} />
      </SidebarHeader>
      <SidebarContent>
        <SidebarGroup>
          <nav aria-label="Account">
            <SidebarMenu>
              {links.map(({ label, href, icon: Icon, active }) => (
                <SidebarMenuItem key={href}>
                  <SidebarMenuButton asChild isActive={active} tooltip={label}>
                    <Link href={href} onClick={closeOnMobile} aria-current={active ? "page" : undefined}>
                      <Icon aria-hidden="true" />
                      <span>{label}</span>
                    </Link>
                  </SidebarMenuButton>
                </SidebarMenuItem>
              ))}
            </SidebarMenu>
          </nav>
        </SidebarGroup>
      </SidebarContent>
      <SidebarFooter>
        <SidebarMenu>
          <SidebarMenuItem>
            <UserMenu
              user={user}
              account={account}
              onNavigate={closeOnMobile}
              trigger={
                <SidebarMenuButton size="lg" title={user.name}>
                  <UserAvatar user={user} className="size-8" />
                  <span className="truncate">{user.name}</span>
                </SidebarMenuButton>
              }
            />
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  );
}
