"use server";

// Server actions are public endpoints: check the input, then let the API decide.
import { z } from "zod";

import { callApi } from "@/lib/api";
import { apiPath } from "@/lib/api-path";
import { createAccountSchema, type CreateAccountValues } from "@/types/account/create-account";
import type { Result } from "@/types/api/result";

export async function createAccount(input: CreateAccountValues): Promise<Result<{ id: string }>> {
  const { name, websiteUrl } = createAccountSchema.parse(input);
  return callApi("POST", "/v1/tenants", z.object({ id: z.uuid() }), {
    name,
    website_url: websiteUrl || null,
  });
}

export async function acceptInvitation(token: string): Promise<Result<{ tenant_id: string }>> {
  return callApi("POST", "/v1/invitations/accept", z.object({ tenant_id: z.uuid() }), {
    token: z.string().min(20).max(200).parse(token),
  });
}

export async function updateAccount(
  tenantId: string,
  input: CreateAccountValues,
): Promise<Result<{ id: string }>> {
  const { name, websiteUrl } = createAccountSchema.parse(input);
  const path = apiPath`/v1/tenants/${z.uuid().parse(tenantId)}`;
  return callApi("PUT", path, z.object({ id: z.uuid() }), {
    name,
    website_url: websiteUrl || null,
  });
}

/** After a rename: the API copies the name in the new token to the member lists. */
export async function syncMyName(): Promise<Result<null>> {
  return callApi("POST", "/v1/me/sync", z.null());
}
