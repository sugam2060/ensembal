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
  return (
    <AppShell account={account} user={{ name: session.user.name, image: session.user.image }}>
      {children}
    </AppShell>
  );
}
