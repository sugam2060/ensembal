import { z } from "zod";

import { accountRoleSchema } from "@/types/account/account";

export const workspaceRoleSchema = z.enum(["editor", "viewer"]);
/** "none" is how a select says "no access"; the API has no such role. */
export const accessSchema = z.enum(["none", "viewer", "editor"]);

export const memberSchema = z.object({
  user_id: z.string(),
  email: z.string(),
  name: z.string(),
  role: accountRoleSchema,
});
export const memberListSchema = z.array(memberSchema);
export const workspaceMemberListSchema = z.array(
  memberSchema.extend({ workspace_role: workspaceRoleSchema }),
);

export type Member = z.infer<typeof memberSchema>;
export type Access = z.infer<typeof accessSchema>;
export type WorkspaceMember = z.infer<typeof workspaceMemberListSchema>[number];
