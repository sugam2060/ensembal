import { z } from "zod";

import { createAccountSchema } from "@/types/account/create-account";

/** Step 1 of registration: the same rule as creating an account later. */
export const registerOrganizationSchema = createAccountSchema.pick({ name: true });

export type RegisterOrganizationValues = z.infer<typeof registerOrganizationSchema>;

/** What the browser remembers until the new owner is signed in. */
export const pendingOrganizationSchema = z.object({
  name: z.string(),
  email: z.string().nullable(), // unknown when signing up with Google
  savedAt: z.number(),
});
