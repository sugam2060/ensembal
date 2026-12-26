"use server";

import { z } from "zod";

import { callApi } from "@/lib/api";
import { apiPath } from "@/lib/api-path";
import type { Result } from "@/types/api/result";
import {
  questionSchema,
  searchResultSchema,
  type SearchResult,
} from "@/types/search/search";

export async function searchDocuments(
  tenantId: string,
  assistantId: string,
  question: string,
): Promise<Result<SearchResult>> {
  const path = apiPath`/v1/tenants/${z.uuid().parse(tenantId)}/assistants/${z.uuid().parse(assistantId)}/search`;
  return callApi("POST", path, searchResultSchema, {
    question: questionSchema.parse(question),
  });
}
