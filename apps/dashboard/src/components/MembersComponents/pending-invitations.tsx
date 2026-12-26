"use client";

import { useQuery } from "@tanstack/react-query";
import { LuMail } from "react-icons/lu";

import { resendInvitation, revokeInvitation } from "@/app/actions/member";
import { EmptyState } from "@/components/shared/empty-state";
import { ListSkeleton, LoadError } from "@/components/shared/query-state";
import { RoleBadge } from "@/components/shared/role-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useApiMutation } from "@/hooks/use-api-mutation";
import { getJson } from "@/lib/query/get-json";
import { queryKeys } from "@/lib/query/keys";
import { invitationListSchema } from "@/types/member/invitation";

const emailLabels = {
  queued: { text: "Sending", variant: "secondary" },
  sent: { text: "Sent", variant: "outline" },
  failed: { text: "Email failed", variant: "destructive" },
} as const;

export function PendingInvitations({ tenantId, isOwner }: { tenantId: string; isOwner: boolean }) {
  const invitations = useQuery({
    queryKey: queryKeys.invitations(tenantId),
    queryFn: () => getJson(`/v1/tenants/${tenantId}/invitations`, invitationListSchema),
    // Watch the worker while something is still on its way.
    refetchInterval: (query) =>
      query.state.data?.some((i) => i.email_status === "queued") ? 3000 : false,
  });
  const resend = useApiMutation(resendInvitation, {
    success: "Sending a new invitation",
    invalidate: queryKeys.invitations(tenantId),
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
        <li key={invitation.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b px-6 py-2.5 text-sm">
          <LuMail className="size-4 text-muted-foreground" aria-hidden="true" />
          <span className="truncate">{invitation.email}</span>
          <span className="ml-auto" />
          {invitation.email_status && (
            <Badge variant={emailLabels[invitation.email_status].variant}>
              {emailLabels[invitation.email_status].text}
            </Badge>
          )}
          <RoleBadge role={invitation.account_role} />
          {(isOwner || invitation.account_role === "member") && (
            <>
              <Button
                variant="ghost"
                size="sm"
                disabled={resend.isPending}
                onClick={() => resend.mutate({ tenantId, invitationId: invitation.id })}
              >
                Resend
              </Button>
              <Button
                variant="ghost"
                size="sm"
                disabled={revoke.isPending}
                onClick={() => revoke.mutate({ tenantId, invitationId: invitation.id })}
              >
                Revoke
              </Button>
            </>
          )}
        </li>
      ))}
    </ul>
  );
}
