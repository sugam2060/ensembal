import { z } from "zod";

import { signUpSchema } from "@/types/auth/sign-up";
import { newPasswordSchema } from "@/types/shared/password";

export const profileSchema = z.object({ name: signUpSchema.shape.name });

export const changePasswordSchema = z
  .object({
    currentPassword: z.string().min(1, "Enter your current password"),
    newPassword: newPasswordSchema,
    confirmPassword: z.string().min(1, "Enter the password again"),
  })
  .refine((values) => values.newPassword === values.confirmPassword, {
    path: ["confirmPassword"],
    error: "The passwords do not match",
  });

export type ProfileValues = z.infer<typeof profileSchema>;
export type ChangePasswordValues = z.infer<typeof changePasswordSchema>;
