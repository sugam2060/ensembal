import { z } from "zod";

import { accessSchema } from "@/types/member/member";

const userId = z.string().regex(/^[\w-]+$/);

export const memberTargetSchema = z.object({ tenantId: z.uuid(), userId });
export const roleChangeSchema = memberTargetSchema.extend({ role: z.enum(["admin", "member"]) });
export const workspaceAccessSchema = memberTargetSchema.extend({
  assistantId: z.uuid(),
  access: accessSchema,
});
export const invitationTargetSchema = z.object({ tenantId: z.uuid(), invitationId: z.uuid() });

export type MemberTarget = z.infer<typeof memberTargetSchema>;
export type RoleChange = z.infer<typeof roleChangeSchema>;
export type WorkspaceAccessChange = z.infer<typeof workspaceAccessSchema>;
export type InvitationTarget = z.infer<typeof invitationTargetSchema>;
