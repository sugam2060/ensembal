import { z } from "zod";

export const suiteSchema = z.enum(["rag", "agent"]);
export const expectedSchema = z.enum(["answer", "cannot_answer"]);

export const caseDraftSchema = z
  .object({
    suite: suiteSchema,
    question: z
      .string()
      .trim()
      .min(1, "Write a question")
      .max(2000, "At most 2000 characters"),
    expected: expectedSchema,
    reference_answer: z
      .string()
      .max(4000, "At most 4000 characters")
      .nullable(),
    critical: z.boolean(),
  })
  .refine(
    (c) => c.expected === "cannot_answer" || !!c.reference_answer?.trim(),
    {
      path: ["reference_answer"],
      error: "Write the expected answer",
    },
  );

const caseSchema = z.object({
  id: z.uuid(),
  suite: suiteSchema,
  question: z.string(),
  expected: expectedSchema,
  reference_answer: z.string().nullable(),
  critical: z.boolean(),
  status: z.enum(["draft", "approved", "archived"]),
  origin: z.enum(["manual", "generated"]),
  category: z.string().nullable(),
  sources: z.array(z.object({ document_id: z.uuid(), quote: z.string() })),
});

export const caseListSchema = z.object({
  cases: z.array(caseSchema),
  max_cases: z.number(),
  max_per_request: z.number(),
});

export const savedCaseSchema = caseSchema;
export const approvedSchema = z.object({ approved: z.number() });
export const generatedSchema = z.object({
  cases: z.array(caseSchema),
  dropped: z.number(),
  cost_nanos: z.number(),
});
export const suggestionSchema = z.object({
  question: z.string(),
  reference_answer: z.string().nullable(),
  cost_nanos: z.number(),
});

export const estimateSchema = z.object({
  model: z.string(),
  judge_model: z.string(),
  cases: z.number(),
  run_nanos: z.number(),
  generation_nanos: z.number(),
  available_nanos: z.number(),
  credit_nanos: z.number(),
});

const runShape = {
  id: z.uuid(),
  suite: suiteSchema,
  status: z.enum(["queued", "running", "completed", "failed"]),
  error: z.string().nullable(),
  model: z.string(),
  judge_model: z.string(),
  total: z.number(),
  done: z.number(),
  pass_count: z.number(),
  critical_failures: z.number(),
  gate_passed: z.boolean().nullable(),
  gate_reasons: z.array(z.string()),
  cost_nanos: z.number(),
  estimate_nanos: z.number(),
  created_at: z.string(),
  rerunning: z.boolean(),
  analysing: z.boolean(),
};

export const runSchema = z.object(runShape);
export const runListSchema = z.array(runSchema);

// counts: it fills the run. trial: shown beside the run, never counted.
const rerunnableSchema = z.enum(["counts", "trial"]).nullable();

export const rerunSchema = z.object({
  counts: z.boolean(),
  status: z.enum(["queued", "running", "done", "failed"]),
  error: z.string().nullable(),
  outcome: z.enum(["answer", "cannot_answer", "error"]).nullable(),
  passed: z.boolean().nullable(),
  answer: z.string().nullable(),
  judge_reason: z.string().nullable(),
  cost_nanos: z.number(),
  created_at: z.string(),
});

const resultSchema = z.object({
  case_id: z.uuid(),
  question: z.string(),
  expected: expectedSchema,
  reference_answer: z.string().nullable(),
  critical: z.boolean(),
  outcome: z.enum(["answer", "cannot_answer", "error"]),
  answer: z.string().nullable(),
  passed: z.boolean(),
  scores: z.record(z.string(), z.number()),
  retrieved: z.array(
    z.object({ title: z.string(), page: z.number().nullable() }),
  ),
  judge_reason: z.string().nullable(),
  latency_ms: z.number().nullable(),
  cost_nanos: z.number().nullable(),
  human_agrees: z.boolean().nullable(),
  rerunnable: rerunnableSchema,
  rerun: rerunSchema.nullable(),
  cause: z
    .enum([
      "did_not_run",
      "passage_missed",
      "refused",
      "answered_instead_of_refusing",
      "wrong_answer",
      "unsupported_claims",
    ])
    .nullable(),
  advice: z.string().nullable(),
});

const tuningSchema = z.record(z.string(), z.number());

export const adviceSchema = z.object({
  status: z.enum(["queued", "running", "done", "failed"]),
  error: z.string().nullable(),
  summary: z.string(),
  instructions: z.string().nullable(),
  tuning: tuningSchema,
  withheld: z.boolean(),
  current_instructions: z.string(),
  current_tuning: tuningSchema,
  stale: z.boolean(),
  cost_nanos: z.number(),
  retry_cases: z.number(),
  retry_nanos: z.number(),
  applied_at: z.string().nullable(),
});

const notRunSchema = z.object({
  case_id: z.uuid(),
  question: z.string().nullable(),
  rerunnable: rerunnableSchema,
  rerun: rerunSchema.nullable(),
});

export const runDetailSchema = z.object({
  ...runShape,
  results: z.array(resultSchema),
  not_run: z.array(notRunSchema),
  advice: adviceSchema.nullable(),
});
export const agreementSchema = z.object({
  labelled: z.number(),
  agreed: z.number(),
});

export type Suite = z.infer<typeof suiteSchema>;
export type CaseDraft = z.infer<typeof caseDraftSchema>;
export type EvalCase = z.infer<typeof caseSchema>;
export type Run = z.infer<typeof runSchema>;
export type Result = z.infer<typeof resultSchema>;
export type NotRun = z.infer<typeof notRunSchema>;
export type Advice = z.infer<typeof adviceSchema>;
