"use server";

import { z } from "zod";

import { callApi } from "@/lib/api";
import { apiPath } from "@/lib/api-path";
import { publishStatusSchema } from "@/types/publishing/publishing";

type Target = { tenantId: string; assistantId: string };

const id = (value: string) => z.uuid().parse(value);

const base = ({ tenantId, assistantId }: Target) =>
  apiPath`/v1/tenants/${id(tenantId)}/assistants/${id(assistantId)}/publishing`;

export async function publishAssistant(target: Target) {
  return callApi("POST", base(target), publishStatusSchema);
}

export async function restoreVersion({ versionId, ...target }: Target & { versionId: string }) {
  return callApi("POST", `${base(target)}/versions/${id(versionId)}`, publishStatusSchema);
}

export async function unpublishAssistant(target: Target) {
  return callApi("DELETE", base(target), publishStatusSchema);
}
