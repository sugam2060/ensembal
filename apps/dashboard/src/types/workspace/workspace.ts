import { z } from "zod";

export const workspaceSchema = z.object({ id: z.uuid(), name: z.string(), can_edit: z.boolean() });
export const workspaceListSchema = z.array(workspaceSchema);

export type Workspace = z.infer<typeof workspaceSchema>;

export const positionSchema = z.enum(["left", "right"]);
export const effortSchema = z.enum(["low", "medium", "high"]);

const themeSchema = z.object({
  primary_color: z.string().regex(/^#[0-9a-fA-F]{6}$/, "Use a color like #5e6ad2"),
});

const count = (min: number, max: number) =>
  z
    .number({ error: "Enter a number" })
    .int("Enter a whole number")
    .min(min, `At least ${min}`)
    .max(max, `At most ${max}`);

const tuningSchema = z
  .object({
    retrieval_top_k: count(1, 100),
    rerank_top_n: count(1, 20),
    effort: effortSchema,
    max_answer_tokens: count(1024, 8192),
  })
  .refine((tuning) => tuning.rerank_top_n <= tuning.retrieval_top_k, {
    path: ["rerank_top_n"],
    error: "Cannot be more than the passages retrieved",
  });

export const workspaceDetailSchema = workspaceSchema.extend({
  greeting: z.string(),
  position: positionSchema,
  theme: themeSchema,
  draft: z
    .object({
      number: z.number(),
      instructions: z.string(),
      model: z.string(),
      tuning: tuningSchema,
    })
    .nullable(),
});

/** The same limits as the API (apps/api/src/workspaces/schemas.py). */
export const createWorkspaceSchema = z.object({
  name: z.string().trim().min(1, "Name the assistant").max(200),
  instructions: z.string().max(20000, "At most 20000 characters"),
  model: z.string().min(1, "Choose a model"),
  greeting: z.string().max(500, "At most 500 characters"),
  position: positionSchema,
  theme: themeSchema,
  tuning: tuningSchema,
});

export type WorkspaceDetail = z.infer<typeof workspaceDetailSchema>;
export type CreateWorkspaceValues = z.infer<typeof createWorkspaceSchema>;
