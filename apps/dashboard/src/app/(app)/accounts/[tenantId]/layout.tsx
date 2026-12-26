import { cookies } from "next/headers";

import { AppShell } from "@/components/dashboard/app-shell";
import { read } from "@/lib/api";
import { apiPath } from "@/lib/api-path";
import { requireSession } from "@/lib/session";
import { accountSchema } from "@/types/account/account";

export default async function AccountLayout({
  children,
  params,
}: LayoutProps<"/accounts/[tenantId]">) {
  const { tenantId } = await params;
  const session = await requireSession();
  const account = await read(apiPath`/v1/tenants/${tenantId}`, accountSchema);
  // Written by the sidebar, so a reload keeps it collapsed without a flash.
  const defaultOpen = (await cookies()).get("sidebar_state")?.value !== "false";
  return (
    <AppShell
      defaultOpen={defaultOpen} account={account} user={{ name: session.user.name, image: session.user.image }}>
      {children}
    </AppShell>
  );
}
