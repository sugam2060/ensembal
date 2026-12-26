"use server";

import { z } from "zod";

import { callApi } from "@/lib/api";
import { apiPath } from "@/lib/api-path";
import type { Result } from "@/types/api/result";
import {
  memberTargetSchema,
  invitationTargetSchema,
  roleChangeSchema,
  workspaceAccessSchema,
  type MemberTarget,
  type InvitationTarget,
  type RoleChange,
  type WorkspaceAccessChange,
} from "@/types/member/actions";
import { inviteSchema, type InviteValues } from "@/types/member/invite";

export async function inviteMember(tenantId: string, input: InviteValues): Promise<Result<unknown>> {
  const { email, accountRole, workspaces } = inviteSchema.parse(input);
  const grants = workspaces
    .filter((w) => w.access !== "none")
    .map((w) => ({ assistant_id: w.assistantId, role: w.access }));
  return callApi("POST", apiPath`/v1/tenants/${z.uuid().parse(tenantId)}/invitations`, z.unknown(), {
    email,
    account_role: accountRole,
    workspaces: accountRole === "member" ? grants : [],
  });
}

export async function resendInvitation(input: InvitationTarget): Promise<Result<unknown>> {
  const { tenantId, invitationId } = invitationTargetSchema.parse(input);
  const path = apiPath`/v1/tenants/${tenantId}/invitations/${invitationId}/resend`;
  return callApi("POST", path, z.unknown());
}

export async function revokeInvitation(input: InvitationTarget): Promise<Result<unknown>> {
  const { tenantId, invitationId } = invitationTargetSchema.parse(input);
  return callApi("DELETE", apiPath`/v1/tenants/${tenantId}/invitations/${invitationId}`, z.unknown());
}

export async function removeMember(input: MemberTarget): Promise<Result<unknown>> {
  const { tenantId, userId } = memberTargetSchema.parse(input);
  return callApi("DELETE", apiPath`/v1/tenants/${tenantId}/members/${userId}`, z.unknown());
}

export async function changeRole(input: RoleChange): Promise<Result<unknown>> {
  const { tenantId, userId, role } = roleChangeSchema.parse(input);
  return callApi("PATCH", apiPath`/v1/tenants/${tenantId}/members/${userId}`, z.unknown(), { role });
}

export async function setWorkspaceAccess(input: WorkspaceAccessChange): Promise<Result<unknown>> {
  const { tenantId, userId, assistantId, access } = workspaceAccessSchema.parse(input);
  const path = apiPath`/v1/tenants/${tenantId}/assistants/${assistantId}/members/${userId}`;
  return access === "none"
    ? callApi("DELETE", path, z.unknown())
    : callApi("PUT", path, z.unknown(), { role: access });
}
