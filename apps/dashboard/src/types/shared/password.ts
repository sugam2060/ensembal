import { z } from "zod";

/** The same limits Better Auth enforces (src/lib/auth.ts). */
export const newPasswordSchema = z
  .string()
  .min(10, "Use at least 10 characters")
  .max(128, "Use at most 128 characters");

export const emailSchema = z.string().trim().min(1, "Enter your email").pipe(z.email("Enter a valid email"));
