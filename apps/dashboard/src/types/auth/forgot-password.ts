import { z } from "zod";

import { emailSchema } from "@/types/shared/password";

export const forgotPasswordSchema = z.object({ email: emailSchema });

export type ForgotPasswordValues = z.infer<typeof forgotPasswordSchema>;
