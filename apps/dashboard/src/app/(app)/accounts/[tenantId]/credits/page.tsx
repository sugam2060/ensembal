import { dehydrate, HydrationBoundary } from "@tanstack/react-query";

import { CreditOverview } from "@/components/CreditComponents/credit-overview";
import { PageHeader } from "@/components/shared/page-header";
import { read } from "@/lib/api";
import { apiPath } from "@/lib/api-path";
import { getQueryClient } from "@/lib/query/client";
import { queryKeys } from "@/lib/query/keys";
import { requireSession } from "@/lib/session";
import { creditOverviewSchema } from "@/types/credit/credit";

export default async function Credits({ params }: PageProps<"/accounts/[tenantId]/credits">) {
  const { tenantId } = await params;
  await requireSession();
  // A member gets 403 here, which shows the not-found page.
  const overview = await read(apiPath`/v1/tenants/${tenantId}/credits`, creditOverviewSchema);

  const queryClient = getQueryClient();
  queryClient.setQueryData(queryKeys.credits(tenantId), overview);

  return (
    <HydrationBoundary state={dehydrate(queryClient)}>
      <PageHeader
        title="Credits"
        description="Each assistant spends only what you allocate to it. The rest stays unallocated."
      />
      <CreditOverview tenantId={tenantId} />
    </HydrationBoundary>
  );
}
