import { z } from "zod";

import { newPasswordSchema } from "@/types/shared/password";

export const resetPasswordSchema = z.object({ password: newPasswordSchema });

export type ResetPasswordValues = z.infer<typeof resetPasswordSchema>;
