"use client";

import { useQuery } from "@tanstack/react-query";
import { LuMail } from "react-icons/lu";

import { revokeInvitation } from "@/app/actions/member";
import { EmptyState } from "@/components/shared/empty-state";
import { ListSkeleton, LoadError } from "@/components/shared/query-state";
import { RoleBadge } from "@/components/shared/role-badge";
import { Button } from "@/components/ui/button";
import { useApiMutation } from "@/hooks/use-api-mutation";
import { getJson } from "@/lib/query/get-json";
import { queryKeys } from "@/lib/query/keys";
import { invitationListSchema } from "@/types/member/invitation";

export function PendingInvitations({ tenantId, isOwner }: { tenantId: string; isOwner: boolean }) {
  const invitations = useQuery({
    queryKey: queryKeys.invitations(tenantId),
    queryFn: () => getJson(`/v1/tenants/${tenantId}/invitations`, invitationListSchema),
  });
  const revoke = useApiMutation(revokeInvitation, {
    success: "Invitation revoked",
    invalidate: queryKeys.invitations(tenantId),
  });
  if (invitations.isPending) return <ListSkeleton />;
  if (invitations.isError) return <LoadError onRetry={() => void invitations.refetch()} />;
  if (invitations.data.length === 0) {
    return <EmptyState icon={LuMail} title="No invitations are waiting" />;
  }
  return (
    <ul>
      {invitations.data.map((invitation) => (
        <li key={invitation.id} className="flex items-center gap-3 border-b px-6 py-2.5 text-sm">
          <LuMail className="size-4 text-muted-foreground" aria-hidden="true" />
          <span className="truncate">{invitation.email}</span>
          <span className="ml-auto" />
          <RoleBadge role={invitation.account_role} />
          {(isOwner || invitation.account_role === "member") && (
            <Button
              variant="ghost"
              size="sm"
              disabled={revoke.isPending}
              onClick={() => revoke.mutate({ tenantId, invitationId: invitation.id })}
            >
              Revoke
            </Button>
          )}
        </li>
      ))}
    </ul>
  );
}
