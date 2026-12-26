import { z } from "zod";

export const createAccountSchema = z.object({
  name: z.string().trim().min(1, "Enter your organization's name").max(200),
  websiteUrl: z.union([z.literal(""), z.url({ protocol: /^https?$/, error: "Enter a full address, like https://example.com" })]),
});

export type CreateAccountValues = z.infer<typeof createAccountSchema>;
