"use client";

import { useQueries, useQuery } from "@tanstack/react-query";

import { MemberActions } from "@/components/MembersComponents/member-actions";
import { WorkspaceAccess } from "@/components/MembersComponents/workspace-access";
import { InitialsAvatar } from "@/components/shared/initials-avatar";
import { ListSkeleton, LoadError } from "@/components/shared/query-state";
import { RoleBadge } from "@/components/shared/role-badge";
import { getJson } from "@/lib/query/get-json";
import { queryKeys } from "@/lib/query/keys";
import { memberListSchema, workspaceMemberListSchema } from "@/types/member/member";
import type { Workspace } from "@/types/workspace/workspace";

type Props = { tenantId: string; workspaces: Workspace[]; isOwner: boolean };

export function MemberList({ tenantId, workspaces, isOwner }: Props) {
  const members = useQuery({
    queryKey: queryKeys.members(tenantId),
    queryFn: () => getJson(`/v1/tenants/${tenantId}/members`, memberListSchema),
  });
  const access = useQueries({
    queries: workspaces.map((workspace) => ({
      queryKey: queryKeys.workspaceMembers(tenantId, workspace.id),
      queryFn: () =>
        getJson(
          `/v1/tenants/${tenantId}/assistants/${workspace.id}/members`,
          workspaceMemberListSchema,
        ),
    })),
  });
  if (members.isPending) return <ListSkeleton />;
  if (members.isError) return <LoadError onRetry={() => void members.refetch()} />;
  return (
    <ul>
      {members.data.map((member) => (
        <li key={member.user_id} className="border-b px-6 py-3">
          <div className="flex flex-wrap items-center gap-3">
            <InitialsAvatar name={member.name || member.email} />
            <div className="min-w-0">
              <p className="truncate text-sm font-medium">{member.name || member.email}</p>
              <p className="truncate text-xs text-muted-foreground">{member.email}</p>
            </div>
            <span className="ml-auto" />
            <RoleBadge role={member.role} />
            <MemberActions tenantId={tenantId} member={member} isOwner={isOwner} />
          </div>
          {member.role === "member" && workspaces.length > 0 && (
            <div className="mt-2 max-w-sm space-y-1.5 pl-9">
              {workspaces.map((workspace, index) => {
                // Not loaded must not read as "No access".
                const grants = access[index]?.data;
                if (!grants) {
                  return (
                    <p key={workspace.id} className="text-sm text-muted-foreground">
                      {workspace.name}: {access[index]?.isError ? "could not load access" : "loading"}
                    </p>
                  );
                }
                return (
                  <WorkspaceAccess
                    key={workspace.id}
                    tenantId={tenantId}
                    userId={member.user_id}
                    workspace={workspace}
                    value={
                      grants.find((m) => m.user_id === member.user_id)?.workspace_role ?? "none"
                    }
                  />
                );
              })}
            </div>
          )}
        </li>
      ))}
    </ul>
  );
}
