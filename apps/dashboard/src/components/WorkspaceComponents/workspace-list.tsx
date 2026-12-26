"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { LuBot, LuLayoutGrid } from "react-icons/lu";

import { EmptyState } from "@/components/shared/empty-state";
import { ListSkeleton, LoadError } from "@/components/shared/query-state";
import { Badge } from "@/components/ui/badge";
import { getJson } from "@/lib/query/get-json";
import { queryKeys } from "@/lib/query/keys";
import type { AccountRole } from "@/types/account/account";
import { workspaceListSchema } from "@/types/workspace/workspace";

export function WorkspaceList({ tenantId, role }: { tenantId: string; role: AccountRole }) {
  const workspaces = useQuery({
    queryKey: queryKeys.workspaces(tenantId),
    queryFn: () => getJson(`/v1/tenants/${tenantId}/assistants`, workspaceListSchema),
  });
  if (workspaces.isPending) return <ListSkeleton />;
  if (workspaces.isError) return <LoadError onRetry={() => void workspaces.refetch()} />;
  if (workspaces.data.length === 0) {
    return (
      <EmptyState icon={LuLayoutGrid} title="No assistants yet">
        {role === "member"
          ? "Ask an owner or admin for access."
          : "An assistant answers questions from its own documents."}
      </EmptyState>
    );
  }
  return (
    <ul>
      {workspaces.data.map((workspace) => (
        <li key={workspace.id} className="border-b">
          <Link
            href={`/accounts/${tenantId}/workspaces/${workspace.id}`}
            className="flex items-center gap-3 px-6 py-2.5 text-sm hover:bg-accent/60"
          >
            <LuBot className="size-4 text-muted-foreground" aria-hidden="true" />
            <span className="truncate font-medium">{workspace.name}</span>
            <Badge variant="outline" className="ml-auto text-muted-foreground">
              {workspace.can_edit ? "Can edit" : "Read only"}
            </Badge>
          </Link>
        </li>
      ))}
    </ul>
  );
}
