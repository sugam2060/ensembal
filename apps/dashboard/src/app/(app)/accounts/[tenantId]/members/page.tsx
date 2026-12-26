import { dehydrate, HydrationBoundary } from "@tanstack/react-query";

import { InviteDialog } from "@/components/MembersComponents/invite-dialog";
import { MemberList } from "@/components/MembersComponents/member-list";
import { PendingInvitations } from "@/components/MembersComponents/pending-invitations";
import { PageHeader } from "@/components/shared/page-header";
import { read } from "@/lib/api";
import { apiPath } from "@/lib/api-path";
import { getQueryClient } from "@/lib/query/client";
import { queryKeys } from "@/lib/query/keys";
import { requireSession } from "@/lib/session";
import { accountSchema } from "@/types/account/account";
import { invitationListSchema } from "@/types/member/invitation";
import { memberListSchema, workspaceMemberListSchema } from "@/types/member/member";
import { workspaceListSchema } from "@/types/workspace/workspace";

export default async function Members({ params }: PageProps<"/accounts/[tenantId]/members">) {
  const { tenantId } = await params;
  await requireSession();
  const base = apiPath`/v1/tenants/${tenantId}`;
  const account = await read(base, accountSchema);
  // A member gets 403 here, which shows the not-found page.
  const members = await read(`${base}/members`, memberListSchema);
  const invitations = await read(`${base}/invitations`, invitationListSchema);
  const workspaces = await read(`${base}/assistants`, workspaceListSchema);

  const queryClient = getQueryClient();
  queryClient.setQueryData(queryKeys.members(account.id), members);
  queryClient.setQueryData(queryKeys.invitations(account.id), invitations);
  await Promise.all(
    workspaces.map(async (workspace) => {
      queryClient.setQueryData(
        queryKeys.workspaceMembers(account.id, workspace.id),
        await read(
          `${base}${apiPath`/assistants/${workspace.id}/members`}`,
          workspaceMemberListSchema,
        ),
      );
    }),
  );

  const isOwner = account.role === "owner";
  return (
    <HydrationBoundary state={dehydrate(queryClient)}>
      <PageHeader
        title="Members"
        description="Owners and admins reach every assistant. Members reach only theirs."
        action={<InviteDialog tenantId={account.id} workspaces={workspaces} isOwner={isOwner} />}
      />
      <MemberList tenantId={account.id} workspaces={workspaces} isOwner={isOwner} />
      <h2 className="border-b px-6 pt-8 pb-2 text-xs font-medium text-muted-foreground">
        Pending invitations
      </h2>
      <PendingInvitations tenantId={account.id} isOwner={isOwner} />
    </HydrationBoundary>
  );
}
