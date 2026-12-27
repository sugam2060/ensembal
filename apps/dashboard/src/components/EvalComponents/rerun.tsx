"use client";

import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { rerunCase } from "@/app/actions/eval";
import { credits, type PanelProps } from "@/components/EvalComponents/types";
import { Button } from "@/components/ui/button";
import { useApiMutation } from "@/hooks/use-api-mutation";
import { queryKeys } from "@/lib/query/keys";
import type { Result } from "@/types/eval/eval";

const FAILED: Record<string, string> = {
  insufficient_credit: "Not run: out of credit.",
  changed: "Not run: the question or the documents changed first. Try again.",
  interrupted: "Stopped by a restart. Try again.",
  internal: "Stopped by a fault on our side. Try again.",
};

type Props = Pick<PanelProps, "suite" | "target" | "canEdit"> & {
  runId: string;
  caseId: string;
  kind: Result["rerunnable"];
  latest: Result["rerun"];
  creditNanos?: number;
};

/** The button that runs one case again, and what came of the last time. */
export function Rerun({
  suite,
  target,
  canEdit,
  runId,
  caseId,
  kind,
  latest,
  creditNanos,
}: Props) {
  const { tenantId, assistantId } = target;
  const queryClient = useQueryClient();
  const start = useApiMutation(() => rerunCase(target, runId, caseId), {
    onSuccess: (asked) => {
      toast.success(asked.counts ? "Running this case" : "Trial started");
      void queryClient.invalidateQueries({
        queryKey: queryKeys.evals(tenantId, assistantId, "runs", suite),
      });
    },
  });
  const going = latest?.status === "queued" || latest?.status === "running";

  return (
    <div className="space-y-2">
      {going && (
        <p className="text-xs text-muted-foreground" role="status">
          Running this case again…
        </p>
      )}
      {latest?.status === "failed" && (
        <p className="text-xs text-destructive">
          {FAILED[latest.error ?? ""] ?? latest.error}
        </p>
      )}
      {latest?.status === "done" && !latest.counts && (
        <div className="space-y-1 rounded-md border border-dashed p-3 text-sm wrap-anywhere">
          <p className="font-medium">
            Trial:{" "}
            {latest.outcome === "error"
              ? "could not be run"
              : latest.passed
                ? "passes"
                : "fails"}
            <span className="font-normal text-muted-foreground">
              {" "}
              · not counted. Start a new run to check it.
            </span>
          </p>
          {latest.answer !== null && (
            <p className="whitespace-pre-wrap">{latest.answer}</p>
          )}
          {latest.judge_reason && (
            <p className="text-destructive">{latest.judge_reason}</p>
          )}
          {creditNanos ? (
            <p className="text-xs text-muted-foreground tabular-nums">
              {credits(latest.cost_nanos, creditNanos)} credits
            </p>
          ) : null}
        </div>
      )}
      {canEdit && kind && (
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <Button
            size="xs"
            variant="outline"
            disabled={start.isPending}
            onClick={() => start.mutate(undefined)}
          >
            {kind === "counts" ? "Run this case" : "Try again"}
          </Button>
          <span className="text-muted-foreground">
            {kind === "counts"
              ? "Counts towards this run."
              : suite === "rag"
                ? "A trial with the current retrieval settings and documents. Instructions do not change retrieval."
                : "A trial with the current instructions and settings. It does not count."}
          </span>
        </div>
      )}
    </div>
  );
}
