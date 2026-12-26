"use client";

import Link from "next/link";
import { useTheme } from "next-themes";
import type { ReactNode } from "react";
import { LuBuilding2, LuLogOut, LuMonitor, LuMoon, LuSun, LuUserCog } from "react-icons/lu";
import { toast } from "sonner";

import { RoleBadge } from "@/components/shared/role-badge";
import { UserAvatar } from "@/components/shared/user-avatar";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { authClient } from "@/lib/auth-client";
import { cn } from "@/lib/utils";
import type { Account } from "@/types/account/account";
import type { MenuUser } from "@/types/auth/menu-user";

const THEMES = [
  { value: "light", label: "Light", icon: LuSun },
  { value: "dark", label: "Dark", icon: LuMoon },
  { value: "system", label: "System", icon: LuMonitor },
];

type Props = {
  user: MenuUser;
  /** The organization being viewed; the role belongs to it. */
  account?: Account;
  className?: string;
  onNavigate?: () => void;
  /** Replaces the plain button, inside the sidebar. */
  trigger?: ReactNode;
};

export function UserMenu({ user, account, className, onNavigate, trigger }: Props) {
  const { theme, setTheme } = useTheme();

  async function signOut() {
    const { error } = await authClient.signOut();
    if (error) return void toast.error("Could not sign out. Try again.");
    // A full load also empties the query cache, so the next person starts clean.
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    window.location.assign("/sign-in");
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        {trigger ?? (
          <Button variant="ghost" className={cn("justify-start gap-2 font-normal", className)}>
            <UserAvatar user={user} />
            <span className="truncate">{user.name}</span>
          </Button>
        )}
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-56">
        <DropdownMenuLabel className="flex items-center gap-2">
          <UserAvatar user={user} className="size-8" />
          <div className="min-w-0 space-y-1">
            <p className="truncate">{user.name}</p>
            {account && (
              <p className="flex items-center gap-1.5 text-xs font-normal text-muted-foreground">
                <RoleBadge role={account.role} />
                <span className="truncate">{account.name}</span>
              </p>
            )}
          </div>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem asChild>
          <Link href="/settings" {...(onNavigate ? { onClick: onNavigate } : {})}>
            <LuUserCog aria-hidden="true" />
            Account settings
          </Link>
        </DropdownMenuItem>
        {/* Hiding is for tidiness; the API is what refuses members. */}
        {account && account.role !== "member" && (
          <DropdownMenuItem asChild>
            <Link
              href={`/accounts/${account.id}/settings`}
              {...(onNavigate ? { onClick: onNavigate } : {})}
            >
              <LuBuilding2 aria-hidden="true" />
              Organization settings
            </Link>
          </DropdownMenuItem>
        )}
        <DropdownMenuSeparator />
        <DropdownMenuLabel className="text-muted-foreground">Theme</DropdownMenuLabel>
        <DropdownMenuRadioGroup value={theme ?? "dark"} onValueChange={setTheme}>
          {THEMES.map(({ value, label, icon: Icon }) => (
            <DropdownMenuRadioItem key={value} value={value}>
              <Icon aria-hidden="true" />
              {label}
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => void signOut()}>
          <LuLogOut aria-hidden="true" />
          Sign out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
