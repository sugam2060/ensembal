import { dehydrate, HydrationBoundary } from "@tanstack/react-query";
import Link from "next/link";
import { LuPlus } from "react-icons/lu";

import { AccountList } from "@/components/dashboard/account-list";
import { Button } from "@/components/ui/button";
import { read } from "@/lib/api";
import { getQueryClient } from "@/lib/query/client";
import { queryKeys } from "@/lib/query/keys";
import { requireSession } from "@/lib/session";
import { accountListSchema } from "@/types/account/account";

export default async function Home() {
  // Layouts and pages render together, so each page checks the session itself.
  const session = await requireSession();
  const queryClient = getQueryClient();
  queryClient.setQueryData(queryKeys.accounts, await read("/v1/tenants", accountListSchema));
  return (
    <HydrationBoundary state={dehydrate(queryClient)}>
      <div className="flex items-center justify-between gap-3">
        <h1 className="text-xl font-semibold">Your accounts</h1>
        <Button asChild variant="outline">
          <Link href="/accounts/new">
            <LuPlus aria-hidden="true" />
            New account
          </Link>
        </Button>
      </div>
      <AccountList email={session.user.email} />
    </HydrationBoundary>
  );
}
