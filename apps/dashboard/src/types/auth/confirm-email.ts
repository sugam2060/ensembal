import { z } from "zod";

export const confirmEmailSchema = z.object({
  password: z.string().min(1, "Enter the password you chose"),
});

export type ConfirmEmailValues = z.infer<typeof confirmEmailSchema>;
