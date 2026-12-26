"use client";

import { LuShield, LuShieldOff, LuTrash2 } from "react-icons/lu";

import { changeRole, removeMember } from "@/app/actions/member";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { Button } from "@/components/ui/button";
import { useApiMutation } from "@/hooks/use-api-mutation";
import { queryKeys } from "@/lib/query/keys";
import type { Member } from "@/types/member/member";

type Props = { tenantId: string; member: Member; isOwner: boolean };

/** What is shown here is a convenience; the API decides what is allowed. */
export function MemberActions({ tenantId, member, isOwner }: Props) {
  const invalidate = queryKeys.members(tenantId);
  const role = useApiMutation(changeRole, { success: "Role changed", invalidate });
  const remove = useApiMutation(removeMember, { success: "Member removed", invalidate });
  const name = member.name || member.email;
  const target = { tenantId, userId: member.user_id };
  if (member.role === "owner") return null;
  return (
    <div className="flex gap-1">
      {isOwner && (
        <ConfirmDialog
          trigger={
            <Button variant="ghost" size="sm" disabled={role.isPending}>
              {member.role === "admin" ? (
                <LuShieldOff aria-hidden="true" />
              ) : (
                <LuShield aria-hidden="true" />
              )}
              {member.role === "admin" ? "Make member" : "Make admin"}
            </Button>
          }
          title={member.role === "admin" ? `Make ${name} a member?` : `Make ${name} an admin?`}
          description={
            member.role === "admin"
              ? "They will reach no assistants until you grant them again."
              : "Admins reach every assistant and can invite and remove members."
          }
          confirm="Change role"
          onConfirm={() =>
            role.mutate({ ...target, role: member.role === "admin" ? "member" : "admin" })
          }
        />
      )}
      {(member.role === "member" || isOwner) && (
        <ConfirmDialog
          trigger={
            <Button
              variant="ghost"
              size="icon-sm"
              aria-label={`Remove ${name}`}
              disabled={remove.isPending}
            >
              <LuTrash2 aria-hidden="true" />
            </Button>
          }
          title={`Remove ${name}?`}
          description="Their access to this account ends at once."
          confirm="Remove"
          onConfirm={() => remove.mutate(target)}
        />
      )}
    </div>
  );
}
