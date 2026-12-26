import { z } from "zod";

import { emailSchema, newPasswordSchema } from "@/types/shared/password";

export const signUpSchema = z.object({
  name: z.string().trim().min(1, "Enter your name").max(200),
  email: emailSchema,
  password: newPasswordSchema,
});

export type SignUpValues = z.infer<typeof signUpSchema>;
