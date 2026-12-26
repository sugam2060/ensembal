import { z } from "zod";

/** The same limit as the API (apps/api/src/ingestion/limits.py). */
export const MAX_UPLOAD_BYTES = 20 * 1024 * 1024;

export const documentListSchema = z.array(
  z.object({
    id: z.uuid(),
    title: z.string(),
    version: z.number().int(),
    status: z.enum(["pending", "processing", "ready", "failed"]),
    error_code: z.string().nullable(),
    pages: z.number().int().nullable(),
    chunks: z.number().int(),
    updated_at: z.string(),
  }),
);

export const uploadedSchema = z.object({ version: z.number().int(), queued: z.boolean() });

export const chunkPageSchema = z.object({
  total: z.number().int(),
  items: z.array(
    z.object({
      id: z.uuid(),
      ordinal: z.number().int(),
      kind: z.enum(["text", "table", "figure"]),
      heading: z.string().nullable(),
      page: z.number().int().nullable(),
      token_count: z.number().int(),
      embedding_model: z.string(),
      content: z.string(),
    }),
  ),
});

export const fileSchema = z
  .instanceof(File, { error: "Choose a PDF file" })
  .refine((file) => file.size > 0 && file.name.toLowerCase().endsWith(".pdf"), "Choose a PDF file")
  .refine((file) => file.size <= MAX_UPLOAD_BYTES, "The file is larger than 20 MB");

export type DocumentSummary = z.infer<typeof documentListSchema>[number];
export type Uploaded = z.infer<typeof uploadedSchema>;

/** What the error codes of a failed document mean to the person who uploaded it. */
export const FAILURES: Record<string, string> = {
  unreadable: "The file could not be read. Check that it opens and has text or pictures.",
  timeout: "Reading the file took too long. Try a smaller file.",
  provider: "The document reader could not be reached. Upload the file again.",
  insufficient_credit: "Not enough credit. Allocate more, then upload the file again.",
  job_lost: "The document reader no longer has the result. Upload the file again.",
  storage: "The file could not be saved. Upload it again.",
  not_configured: "Document processing is not set up on the server. An API key is missing.",
  indexing_failed: "The file was read but could not be indexed. Upload it again to retry.",
  internal: "Something went wrong on our side. Upload the file again.",
};
