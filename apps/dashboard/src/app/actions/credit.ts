"use server";

import { callApi } from "@/lib/api";
import { apiPath } from "@/lib/api-path";
import type { Result } from "@/types/api/result";
import { creditOverviewSchema, transferSchema, type TransferInput } from "@/types/credit/credit";

export async function transferCredit(input: TransferInput): Promise<Result<unknown>> {
  const { tenantId, assistantId, amountNanos } = transferSchema.parse(input);
  const path = apiPath`/v1/tenants/${tenantId}/assistants/${assistantId}/credit-transfers`;
  return callApi("POST", path, creditOverviewSchema, { amount_nanos: amountNanos });
}
