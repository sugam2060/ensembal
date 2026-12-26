import { z } from "zod";

export const accountRoleSchema = z.enum(["owner", "admin", "member"]);
export const accountSchema = z.object({ id: z.uuid(), name: z.string(), role: accountRoleSchema });
export const accountListSchema = z.array(accountSchema);
export const accountDetailSchema = accountSchema.extend({ website_url: z.string().nullable() });

export type AccountRole = z.infer<typeof accountRoleSchema>;
export type Account = z.infer<typeof accountSchema>;
