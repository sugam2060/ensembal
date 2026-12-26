import { z } from "zod";

export const questionSchema = z
  .string()
  .trim()
  .min(1, "Ask a question")
  .max(2000, "At most 2000 characters");

const passageSchema = z.object({
  chunk_id: z.uuid(),
  title: z.string(),
  page: z.number().nullable(),
  heading: z.string().nullable(),
  kind: z.string(),
  content: z.string(),
  vector_rank: z.number().nullable(),
  keyword_rank: z.number().nullable(),
  score: z.number(),
});

export const searchResultSchema = z.object({
  passages: z.array(passageSchema),
  cost_nanos: z.number(),
  credit_nanos: z.number(),
});

export type SearchResult = z.infer<typeof searchResultSchema>;
