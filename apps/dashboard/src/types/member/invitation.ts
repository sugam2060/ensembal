import { z } from "zod";

export const invitationSchema = z.object({
  id: z.uuid(),
  email: z.string(),
  account_role: z.enum(["admin", "member"]),
  expires_at: z.string(),
});
export const invitationListSchema = z.array(invitationSchema);

export type Invitation = z.infer<typeof invitationSchema>;
