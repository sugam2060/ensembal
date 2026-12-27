import { z } from "zod";

export const chatSchema = z.object({
  question: z
    .string()
    .trim()
    .min(1, "Ask a question")
    .max(2000, "At most 2000 characters"),
  history: z
    .array(
      z.object({
        role: z.enum(["user", "assistant"]),
        text: z.string().min(1).max(8000),
      }),
    )
    .max(10),
});

const passageSchema = z.object({
  chunk_id: z.uuid(),
  title: z.string(),
  page: z.number().nullable(),
  content: z.string(),
});

export const chatReplySchema = z.object({
  text: z.string(),
  refusal: z.string().nullable(),
  passages: z.array(passageSchema),
  searches: z.number(),
  cost_nanos: z.number(),
  credit_nanos: z.number(),
});

export type ChatRequest = z.infer<typeof chatSchema>;
export type ChatReply = z.infer<typeof chatReplySchema>;
export type Exchange = { question: string; reply: ChatReply };
