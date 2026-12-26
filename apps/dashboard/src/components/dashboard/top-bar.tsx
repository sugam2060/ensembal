import Link from "next/link";

import { UserMenu } from "@/components/dashboard/user-menu";
import { Logo } from "@/components/shared/logo";
import type { MenuUser } from "@/types/auth/menu-user";

export function TopBar({ user }: { user: MenuUser }) {
  return (
    <header className="flex items-center justify-between gap-3 border-b px-4 py-2">
      <Link href="/">
        <Logo />
      </Link>
      <UserMenu user={user} className="max-w-64 min-w-0 shrink" />
    </header>
  );
}
