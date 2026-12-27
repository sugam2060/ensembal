"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { resumeRun, startRun } from "@/app/actions/eval";
import { ModelSelect } from "@/components/EvalComponents/model-select";
import { RunResults } from "@/components/EvalComponents/run-results";
import {
  credits,
  heading,
  type PanelProps,
} from "@/components/EvalComponents/types";
import { ListSkeleton, LoadError } from "@/components/shared/query-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { useApiMutation } from "@/hooks/use-api-mutation";
import { getJson } from "@/lib/query/get-json";
import { queryKeys } from "@/lib/query/keys";
import {
  agreementSchema,
  estimateSchema,
  runListSchema,
  type Run,
} from "@/types/eval/eval";

const STOPPED: Record<string, string> = {
  insufficient_credit: "Stopped: out of credit. Add credit, then resume.",
  cases_failed: "Some questions could not be run. Resume to try them again.",
  cases_changed:
    "Its questions were edited or removed while it ran. Start a new run.",
  documents_changed: "The documents changed while it ran. Start a new run.",
  interrupted: "Stopped by a restart. Resume to finish.",
  internal: "Stopped by a fault on our side. Resume to try again.",
};

export function RunSection({
  suite,
  target,
  canEdit,
  models,
  draftModel,
}: PanelProps) {
  const { tenantId, assistantId } = target;
  const base = `/v1/tenants/${tenantId}/assistants/${assistantId}/evals`;
  const key = queryKeys.evals(tenantId, assistantId, "runs", suite);
  const queryClient = useQueryClient();
  const [judge, setJudge] = useState(draftModel ?? "");
  const [open, setOpen] = useState<string | null>(null);

  const runs = useQuery({
    queryKey: key,
    queryFn: () => getJson(`${base}/runs?suite=${suite}`, runListSchema),
    refetchInterval: (query) =>
      query.state.data?.some(
        (r) =>
          r.status === "queued" ||
          r.status === "running" ||
          r.rerunning ||
          r.analysing,
      )
        ? 3000
        : false,
  });
  // Approved cases change the price, so it is asked again whenever this mounts or refocuses.
  const estimate = useQuery({
    queryKey: queryKeys.evals(
      tenantId,
      assistantId,
      "cases",
      suite,
      "estimate",
      judge,
    ),
    queryFn: () =>
      getJson(
        `${base}/estimate?${new URLSearchParams({ suite, judge_model: judge }).toString()}`,
        estimateSchema,
      ),
    enabled: !!judge,
  });
  const agreement = useQuery({
    queryKey: queryKeys.evals(tenantId, assistantId, "agreement", suite),
    queryFn: () => getJson(`${base}/agreement?suite=${suite}`, agreementSchema),
  });

  const refresh = () => void queryClient.invalidateQueries({ queryKey: key });
  const start = useApiMutation(
    (model: string) => startRun(target, suite, model),
    {
      success: "Run started",
      onSuccess: refresh,
    },
  );
  const resume = useApiMutation((id: string) => resumeRun(target, id), {
    success: "Resumed",
    onSuccess: refresh,
  });

  const busy = runs.data?.some(
    (r) => r.status === "queued" || r.status === "running",
  );
  const price = estimate.data;
  const marked = agreement.data;

  return (
    <section aria-label="Runs">
      <h2 className={heading}>Runs</h2>
      {canEdit && (
        <div className="flex flex-wrap items-end gap-3 border-b px-6 py-3">
          <div className="space-y-1">
            <Label htmlFor={`judge-${suite}`}>Judge model</Label>
            <ModelSelect
              id={`judge-${suite}`}
              models={models}
              value={judge}
              onChange={setJudge}
            />
          </div>
          <Button
            disabled={!judge || !price?.cases || busy || start.isPending}
            onClick={() => start.mutate(judge)}
          >
            Run {price?.cases ?? 0} approved
          </Button>
          {price && price.cases > 0 && (
            <p className="text-sm text-muted-foreground">
              About {credits(price.run_nanos, price.credit_nanos)} credits,{" "}
              {credits(price.available_nanos, price.credit_nanos)} available
            </p>
          )}
        </div>
      )}
      {marked && marked.labelled > 0 && (
        <p className="border-b px-6 py-2 text-sm text-muted-foreground">
          You agreed with the judge on {marked.agreed} of {marked.labelled}{" "}
          results ({Math.round((marked.agreed / marked.labelled) * 100)}%). Aim
          for 90% over 50 before trusting it.
        </p>
      )}
      {runs.isPending ? (
        <ListSkeleton />
      ) : runs.isError ? (
        <LoadError onRetry={() => void runs.refetch()} />
      ) : runs.data.length === 0 ? (
        <p className="px-6 py-4 text-sm text-muted-foreground">No runs yet.</p>
      ) : (
        <ul>
          {runs.data.map((run) => (
            <li key={run.id} className="border-b">
              <div className="flex flex-wrap items-center justify-between gap-3 px-6 py-3">
                <RunSummary run={run} creditNanos={price?.credit_nanos} />
                <div className="flex gap-2">
                  {canEdit &&
                    run.status === "failed" &&
                    !run.error?.endsWith("_changed") && (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={resume.isPending || run.rerunning}
                        onClick={() => resume.mutate(run.id)}
                      >
                        Resume
                      </Button>
                    )}
                  <Button
                    size="sm"
                    variant="ghost"
                    aria-expanded={open === run.id}
                    onClick={() => setOpen(open === run.id ? null : run.id)}
                  >
                    {open === run.id ? "Hide results" : "Results"}
                  </Button>
                </div>
              </div>
              {open === run.id && (
                <RunResults
                  suite={suite}
                  target={target}
                  canEdit={canEdit}
                  run={run}
                  creditNanos={price?.credit_nanos}
                />
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function RunSummary({ run, creditNanos }: { run: Run; creditNanos?: number }) {
  const finished = run.status === "completed";
  return (
    <div className="min-w-0 space-y-1">
      <p className="flex flex-wrap items-center gap-2 text-sm font-medium">
        {finished
          ? `${run.pass_count} of ${run.done} passed`
          : run.status === "failed"
            ? `Not finished: ${run.done} of ${run.total}`
            : `Running: ${run.done} of ${run.total}`}
        {run.gate_passed !== null && (
          <Badge variant={run.gate_passed ? "default" : "destructive"}>
            {run.gate_passed ? "Passed the gate" : "Below the gate"}
          </Badge>
        )}
      </p>
      <p className="text-xs text-muted-foreground tabular-nums">
        {new Date(run.created_at).toISOString().slice(0, 16).replace("T", " ")}{" "}
        UTC · judge {run.judge_model}
        {creditNanos
          ? ` · ${credits(run.cost_nanos, creditNanos)} credits`
          : ""}
      </p>
      {run.error && (
        <p className="text-xs text-destructive">
          {STOPPED[run.error] ?? run.error}
        </p>
      )}
      {run.gate_reasons.map((reason) => (
        <p key={reason} className="text-xs text-muted-foreground">
          {reason}
        </p>
      ))}
    </div>
  );
}
