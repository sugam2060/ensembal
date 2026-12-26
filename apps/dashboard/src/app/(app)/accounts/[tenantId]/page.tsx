import { dehydrate, HydrationBoundary } from "@tanstack/react-query";
import Link from "next/link";
import { LuPlus } from "react-icons/lu";

import { PageHeader } from "@/components/shared/page-header";
import { Button } from "@/components/ui/button";
import { WorkspaceList } from "@/components/WorkspaceComponents/workspace-list";
import { read } from "@/lib/api";
import { apiPath } from "@/lib/api-path";
import { getQueryClient } from "@/lib/query/client";
import { queryKeys } from "@/lib/query/keys";
import { requireSession } from "@/lib/session";
import { accountSchema } from "@/types/account/account";
import { workspaceListSchema } from "@/types/workspace/workspace";

export default async function AccountPage({ params }: PageProps<"/accounts/[tenantId]">) {
  const { tenantId } = await params;
  await requireSession();
  const account = await read(apiPath`/v1/tenants/${tenantId}`, accountSchema);
  const queryClient = getQueryClient();
  queryClient.setQueryData(
    queryKeys.workspaces(account.id),
    await read(apiPath`/v1/tenants/${account.id}/assistants`, workspaceListSchema),
  );
  return (
    <HydrationBoundary state={dehydrate(queryClient)}>
      <PageHeader
        title="Assistants"
        description={`Your role: ${account.role}`}
        action={
          account.role === "member" ? undefined : (
            <Button asChild>
              <Link href={`/accounts/${account.id}/workspaces/new`}>
                <LuPlus aria-hidden="true" />
                New assistant
              </Link>
            </Button>
          )
        }
      />
      <WorkspaceList tenantId={account.id} role={account.role} />
    </HydrationBoundary>
  );
}
