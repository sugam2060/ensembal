"use server";

import { z } from "zod";

import { callApi } from "@/lib/api";
import { apiPath } from "@/lib/api-path";
import type { Result } from "@/types/api/result";
import {
  chatReplySchema,
  chatSchema,
  type ChatReply,
  type ChatRequest,
} from "@/types/chat/chat";

export async function testChat(
  tenantId: string,
  assistantId: string,
  input: ChatRequest,
): Promise<Result<ChatReply>> {
  const path = apiPath`/v1/tenants/${z.uuid().parse(tenantId)}/assistants/${z.uuid().parse(assistantId)}/chat`;
  return callApi("POST", path, chatReplySchema, chatSchema.parse(input));
}
