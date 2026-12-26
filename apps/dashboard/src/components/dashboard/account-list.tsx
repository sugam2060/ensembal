"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { LuBuilding2, LuChevronRight } from "react-icons/lu";

import { EmptyState } from "@/components/shared/empty-state";
import { InitialsAvatar } from "@/components/shared/initials-avatar";
import { ListSkeleton, LoadError } from "@/components/shared/query-state";
import { RoleBadge } from "@/components/shared/role-badge";
import { getJson } from "@/lib/query/get-json";
import { queryKeys } from "@/lib/query/keys";
import { accountListSchema } from "@/types/account/account";

export function AccountList() {
  const accounts = useQuery({
    queryKey: queryKeys.accounts,
    queryFn: () => getJson("/v1/tenants", accountListSchema),
  });
  if (accounts.isPending) return <ListSkeleton />;
  if (accounts.isError) return <LoadError onRetry={() => void accounts.refetch()} />;
  if (accounts.data.length === 0) {
    return (
      <EmptyState icon={LuBuilding2} title="No accounts yet">
        Create one for your organization, or open the link in your invitation email.
      </EmptyState>
    );
  }
  return (
    <ul className="divide-y overflow-hidden rounded-lg border bg-card">
      {accounts.data.map((account) => (
        <li key={account.id}>
          <Link
            href={`/accounts/${account.id}`}
            className="flex items-center gap-3 px-4 py-3 text-sm hover:bg-accent"
          >
            <InitialsAvatar name={account.name} />
            <span className="truncate font-medium">{account.name}</span>
            <span className="ml-auto" />
            <RoleBadge role={account.role} />
            <LuChevronRight className="size-4 text-muted-foreground" aria-hidden="true" />
          </Link>
        </li>
      ))}
    </ul>
  );
}
