import { z } from "zod";

import { accessSchema } from "@/types/member/member";
import { emailSchema } from "@/types/shared/password";

export const inviteSchema = z.object({
  email: emailSchema,
  accountRole: z.enum(["member", "admin"]),
  workspaces: z.array(z.object({ assistantId: z.uuid(), access: accessSchema })).max(100),
});

export type InviteValues = z.infer<typeof inviteSchema>;
