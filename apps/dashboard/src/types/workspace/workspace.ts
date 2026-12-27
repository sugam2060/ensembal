import { z } from "zod";

export const workspaceSchema = z.object({
  id: z.uuid(),
  name: z.string(),
  can_edit: z.boolean(),
});
export const workspaceListSchema = z.array(workspaceSchema);

export type Workspace = z.infer<typeof workspaceSchema>;

export const positionSchema = z.enum(["left", "right"]);

export const MODES = {
  auto: "Match the visitor",
  light: "Light",
  dark: "Dark",
} as const;
export const CORNERS = {
  round: "Round",
  soft: "Soft",
  square: "Square",
} as const;
export const MAX_SUGGESTIONS = 3;

const themeSchema = z.object({
  primary_color: z.string().regex(/^#[0-9a-fA-F]{6}$/, "Use a color like #5e6ad2"),
  mode: z.enum(["auto", "light", "dark"]),
  corners: z.enum(["round", "soft", "square"]),
  title: z.string().max(60, "At most 60 characters"),
  suggestions: z
    .array(z.string().max(120, "At most 120 characters"))
    .max(MAX_SUGGESTIONS)
    // The form has a box for each: the empty ones are left out.
    .transform((all) => all.map((one) => one.trim()).filter(Boolean)),
});

const count = (min: number, max: number) =>
  z
    .number({ error: "Enter a number" })
    .int("Enter a whole number")
    .min(min, `At least ${min}`)
    .max(max, `At most ${max}`);

// How a question is answered: editable at any time.
const answerShape = {
  retrieval_top_k: count(1, 100),
  rerank_top_n: count(1, 20),
  max_answer_words: count(15, 1500),
};

const withinRetrieved = (tuning: { retrieval_top_k: number; rerank_top_n: number }) =>
  tuning.rerank_top_n <= tuning.retrieval_top_k;
const RERANK = {
  path: ["rerank_top_n"],
  error: "Cannot be more than the passages retrieved",
};

// With how documents are processed, which is set only when the assistant is created.
const tuningSchema = z
  .object({
    ...answerShape,
    chunk_tokens: count(100, 1500),
    describe_figures: z.boolean(),
  })
  .refine(withinRetrieved, RERANK);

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

/** What an edit sends: anything else in the form is dropped. */
export const updateWorkspaceSchema = createWorkspaceSchema.extend({
  tuning: z.object(answerShape).refine(withinRetrieved, RERANK),
});
