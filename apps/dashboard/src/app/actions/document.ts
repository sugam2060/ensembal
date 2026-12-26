"use server";

import { z } from "zod";

import { callApi } from "@/lib/api";
import { apiPath } from "@/lib/api-path";
import type { Result } from "@/types/api/result";
import { fileSchema, uploadedSchema, type Uploaded } from "@/types/document/document";

export async function uploadDocument(
  tenantId: string,
  assistantId: string,
  form: FormData,
): Promise<Result<Uploaded>> {
  const path = apiPath`/v1/tenants/${z.uuid().parse(tenantId)}/assistants/${z.uuid().parse(assistantId)}/documents`;
  // A new form holding only the checked file, whatever else was posted.
  const body = new FormData();
  body.append("file", fileSchema.parse(form.get("file")));
  return callApi("POST", path, uploadedSchema, body);
}

export async function replaceDocument(
  tenantId: string,
  assistantId: string,
  documentId: string,
  form: FormData,
): Promise<Result<Uploaded>> {
  const path = apiPath`/v1/tenants/${z.uuid().parse(tenantId)}/assistants/${z.uuid().parse(assistantId)}/documents/${z.uuid().parse(documentId)}/versions`;
  const body = new FormData();
  body.append("file", fileSchema.parse(form.get("file")));
  return callApi("POST", path, uploadedSchema, body);
}

export async function deleteDocument(target: {
  tenantId: string;
  assistantId: string;
  documentId: string;
}): Promise<Result<null>> {
  const path = apiPath`/v1/tenants/${z.uuid().parse(target.tenantId)}/assistants/${z.uuid().parse(target.assistantId)}/documents/${z.uuid().parse(target.documentId)}`;
  return callApi("DELETE", path, z.null());
}
