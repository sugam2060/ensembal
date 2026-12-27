"use server";

import { z } from "zod";

import { callApi } from "@/lib/api";
import { apiPath } from "@/lib/api-path";
import type { Result } from "@/types/api/result";
import {
  adviceSchema,
  approvedSchema,
  caseDraftSchema,
  generatedSchema,
  rerunSchema,
  runSchema,
  savedCaseSchema,
  suggestionSchema,
  suiteSchema,
  type CaseDraft,
  type Suite,
} from "@/types/eval/eval";

type Target = { tenantId: string; assistantId: string };

const id = (value: string) => z.uuid().parse(value);

const base = ({ tenantId, assistantId }: Target) =>
  apiPath`/v1/tenants/${id(tenantId)}/assistants/${id(assistantId)}/evals`;

export async function saveCase(
  target: Target,
  draft: CaseDraft,
  caseId?: string,
): Promise<Result<unknown>> {
  const body = caseDraftSchema.parse(draft);
  return caseId
    ? callApi(
        "PUT",
        `${base(target)}/cases/${id(caseId)}`,
        savedCaseSchema,
        body,
      )
    : callApi("POST", `${base(target)}/cases`, savedCaseSchema, body);
}

export async function removeCase(
  target: Target,
  caseId: string,
): Promise<Result<unknown>> {
  return callApi("DELETE", `${base(target)}/cases/${id(caseId)}`, z.null());
}

export async function approveCases(target: Target, caseIds: string[]) {
  const body = { case_ids: z.array(z.uuid()).min(1).parse(caseIds) };
  return callApi("POST", `${base(target)}/cases/approve`, approvedSchema, body);
}

export async function generateCases(
  target: Target,
  suite: Suite,
  count: number,
  model: string,
) {
  const body = {
    suite: suiteSchema.parse(suite),
    count: z.number().int().min(1).max(10).parse(count),
    model: z.string().parse(model),
  };
  return callApi(
    "POST",
    `${base(target)}/cases/generate`,
    generatedSchema,
    body,
  );
}

export async function improveCase(target: Target, draft: CaseDraft) {
  // The expected answer may still be empty: that is one thing to improve.
  const body = {
    ...draft,
    reference_answer: draft.reference_answer?.trim() || "-",
  };
  return callApi(
    "POST",
    `${base(target)}/cases/improve`,
    suggestionSchema,
    body,
  );
}

export async function startRun(
  target: Target,
  suite: Suite,
  judgeModel: string,
) {
  const body = {
    suite: suiteSchema.parse(suite),
    judge_model: z.string().parse(judgeModel),
  };
  return callApi("POST", `${base(target)}/runs`, runSchema, body);
}

export async function resumeRun(target: Target, runId: string) {
  return callApi("POST", `${base(target)}/runs/${id(runId)}/resume`, runSchema);
}

export async function rerunCase(target: Target, runId: string, caseId: string) {
  const path = `${base(target)}/runs/${id(runId)}/cases/${id(caseId)}/rerun`;
  return callApi("POST", path, rerunSchema);
}

export async function analyseRun(target: Target, runId: string) {
  const path = `${base(target)}/runs/${id(runId)}/advice`;
  return callApi("POST", path, adviceSchema);
}

export async function applyAdvice(
  target: Target,
  runId: string,
  instructions: string,
  tuning: Record<string, number>,
) {
  const body = {
    instructions: z.string().max(20000).parse(instructions),
    tuning: z.record(z.string(), z.number().int()).parse(tuning),
  };
  const path = `${base(target)}/runs/${id(runId)}/advice/apply`;
  return callApi("POST", path, adviceSchema, body);
}

export async function labelResult(
  target: Target,
  runId: string,
  caseId: string,
  agrees: boolean | null,
): Promise<Result<unknown>> {
  const path = `${base(target)}/runs/${id(runId)}/results/${id(caseId)}`;
  return callApi("PUT", path, z.null(), {
    agrees: z.boolean().nullable().parse(agrees),
  });
}
