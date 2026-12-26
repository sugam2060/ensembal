import { z } from "zod";

export const invitationSchema = z.object({
  id: z.uuid(),
  email: z.string(),
  account_role: z.enum(["admin", "member"]),
  expires_at: z.string(),
  // null once the record of the email has been purged.
  email_status: z.enum(["queued", "sent", "failed"]).nullable(),
});
export const invitationListSchema = z.array(invitationSchema);

export type Invitation = z.infer<typeof invitationSchema>;
