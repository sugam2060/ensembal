"use client";

import { setWorkspaceAccess } from "@/app/actions/member";
import { AccessSelect } from "@/components/MembersComponents/access-select";
import { useApiMutation } from "@/hooks/use-api-mutation";
import { queryKeys } from "@/lib/query/keys";
import type { Access } from "@/types/member/member";
import type { Workspace } from "@/types/workspace/workspace";

type Props = { tenantId: string; userId: string; workspace: Workspace; value: Access };

export function WorkspaceAccess({ tenantId, userId, workspace, value }: Props) {
  const save = useApiMutation(setWorkspaceAccess, {
    success: "Access updated",
    invalidate: queryKeys.workspaceMembers(tenantId, workspace.id),
  });
  return (
    <div className="flex items-center justify-between gap-3">
      <span className="truncate text-sm text-muted-foreground">{workspace.name}</span>
      <AccessSelect
        label={`Access to ${workspace.name}`}
        value={save.isPending ? save.variables.access : value}
        disabled={save.isPending}
        onChange={(access) =>
          save.mutate({ tenantId, userId, assistantId: workspace.id, access })
        }
      />
    </div>
  );
}
