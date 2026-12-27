import { z } from "zod";

const versionSchema = z.object({
  id: z.uuid(),
  number: z.number(),
  model: z.string(),
  published_at: z.string(),
  is_live: z.boolean(),
});

export const publishStatusSchema = z.object({
  ready: z.boolean(),
  checks: z.array(
    z.object({
      suite: z.enum(["rag", "agent"]),
      problems: z.array(z.string()),
      warnings: z.array(z.string()),
    }),
  ),
  live: versionSchema.nullable(),
  versions: z.array(versionSchema),
});

export type PublishStatus = z.infer<typeof publishStatusSchema>;
