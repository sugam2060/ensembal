"use server";

import { z } from "zod";

import { callApi } from "@/lib/api";
import { apiPath } from "@/lib/api-path";
import type { Result } from "@/types/api/result";
import {
  createWorkspaceSchema,
  updateWorkspaceSchema,
  workspaceDetailSchema,
  type CreateWorkspaceValues,
  type WorkspaceDetail,
} from "@/types/workspace/workspace";

export async function createWorkspace(
  tenantId: string,
  input: CreateWorkspaceValues,
): Promise<Result<WorkspaceDetail>> {
  const path = apiPath`/v1/tenants/${z.uuid().parse(tenantId)}/assistants`;
  return callApi("POST", path, workspaceDetailSchema, createWorkspaceSchema.parse(input));
}

export async function updateWorkspace(
  tenantId: string,
  workspaceId: string,
  input: CreateWorkspaceValues,
): Promise<Result<WorkspaceDetail>> {
  const path = apiPath`/v1/tenants/${z.uuid().parse(tenantId)}/assistants/${z.uuid().parse(workspaceId)}`;
  return callApi("PUT", path, workspaceDetailSchema, updateWorkspaceSchema.parse(input));
}
