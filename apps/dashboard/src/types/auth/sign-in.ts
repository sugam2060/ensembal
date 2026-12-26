import { z } from "zod";

import { emailSchema } from "@/types/shared/password";

export const signInSchema = z.object({
  email: emailSchema,
  password: z.string().min(1, "Enter your password"),
});

export type SignInValues = z.infer<typeof signInSchema>;
