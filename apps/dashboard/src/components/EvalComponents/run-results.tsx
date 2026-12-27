"use client";

import {
  keepPreviousData,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import { labelResult } from "@/app/actions/eval";
import { AdvicePanel } from "@/components/EvalComponents/advice";
import { Rerun } from "@/components/EvalComponents/rerun";
import { credits, type PanelProps } from "@/components/EvalComponents/types";
import { ListSkeleton, LoadError } from "@/components/shared/query-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useApiMutation } from "@/hooks/use-api-mutation";
import { getJson } from "@/lib/query/get-json";
import { queryKeys } from "@/lib/query/keys";
import { runDetailSchema, type Result, type Run } from "@/types/eval/eval";

const NAMES: Record<string, string> = {
  recall: "Quote found",
  mrr: "Rank score",
  context_precision: "Context precision",
  context_recall: "Context recall",
  faithfulness: "Faithfulness",
  searches: "Searches",
  citations: "Citations",
};
const COUNTS = new Set(["searches", "citations"]);
// Worked out from the scores, so it is there whether or not the run was analysed.
const CAUSES: Record<NonNullable<Result["cause"]>, string> = {
  did_not_run: "It could not be run. Run it again.",
  passage_missed: "The passage with the answer was not found.",
  refused: "It refused, although the passages were found.",
  answered_instead_of_refusing: "It answered a question it should refuse.",
  wrong_answer: "The answer was wrong or incomplete.",
  unsupported_claims: "It said things the passages do not support.",
};

type Props = Pick<PanelProps, "suite" | "target" | "canEdit"> & {
  run: Run;
  creditNanos?: number;
};

export function RunResults({
  suite,
  target,
  canEdit,
  run,
  creditNanos,
}: Props) {
  const { tenantId, assistantId } = target;
  const queryClient = useQueryClient();
  // The count is in the key, so results appear as a running run finishes them.
  const detail = useQuery({
    queryKey: queryKeys.evals(
      tenantId,
      assistantId,
      "run",
      run.id,
      `${run.status}-${run.done}-${run.rerunning}-${run.analysing}`,
    ),
    placeholderData: keepPreviousData, // keeps the list up while it is read again
    queryFn: () =>
      getJson(
        `/v1/tenants/${tenantId}/assistants/${assistantId}/evals/runs/${run.id}`,
        runDetailSchema,
      ),
  });
  const label = useApiMutation(
    ({ caseId, agrees }: { caseId: string; agrees: boolean | null }) =>
      labelResult(target, run.id, caseId, agrees),
    {
      onSuccess: () => {
        void detail.refetch();
        void queryClient.invalidateQueries({
          queryKey: queryKeys.evals(tenantId, assistantId, "agreement", suite),
        });
      },
    },
  );

  if (detail.isPending) return <ListSkeleton />;
  if (detail.isError)
    return <LoadError onRetry={() => void detail.refetch()} />;
  const { results, not_run: notRun } = detail.data;
  const rerun = { suite, target, canEdit, runId: run.id, creditNanos };
  if (results.length === 0 && notRun.length === 0) {
    return (
      <p className="px-6 pb-4 text-sm text-muted-foreground">No results yet.</p>
    );
  }

  return (
    <ul className="space-y-3 bg-muted/30 px-6 py-4">
      {detail.data.advice || results.some((r) => !r.passed) ? (
        <li>
          <AdvicePanel
            {...rerun}
            advice={detail.data.advice}
            run={run}
            onChanged={() => void detail.refetch()}
          />
        </li>
      ) : null}
      {results.map((result) => (
        <li
          key={result.case_id}
          className="space-y-2 rounded-lg border bg-background p-4"
        >
          <p className="flex flex-wrap items-center gap-2 text-sm font-medium">
            <Badge variant={result.passed ? "default" : "destructive"}>
              {result.outcome === "error"
                ? "Not run"
                : result.passed
                  ? "Pass"
                  : "Fail"}
            </Badge>
            <span className="min-w-0 wrap-anywhere">{result.question}</span>
          </p>
          {result.cause && (
            <p className="text-sm wrap-anywhere">
              <span className="font-medium">Why: </span>
              {result.advice ?? CAUSES[result.cause]}
            </p>
          )}
          <Answer result={result} />
          <p className="text-xs text-muted-foreground tabular-nums">
            {Object.entries(result.scores)
              .map(
                ([name, value]) =>
                  `${NAMES[name] ?? name} ${COUNTS.has(name) ? value : value.toFixed(2)}`,
              )
              .join(" · ")}
            {result.latency_ms !== null &&
              ` · ${(result.latency_ms / 1000).toFixed(1)} s`}
            {result.cost_nanos !== null &&
              creditNanos &&
              ` · ${credits(result.cost_nanos, creditNanos)} credits`}
          </p>
          {result.retrieved.length > 0 && (
            <details className="text-xs text-muted-foreground">
              <summary className="cursor-pointer">
                {result.retrieved.length} passages retrieved
              </summary>
              <ul className="mt-1 pl-4 wrap-anywhere">
                {result.retrieved.map((passage, index) => (
                  <li key={index}>
                    {passage.title}
                    {passage.page !== null && `, page ${passage.page}`}
                  </li>
                ))}
              </ul>
            </details>
          )}
          {canEdit && result.outcome !== "error" && (
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="text-muted-foreground">
                Is this verdict right?
              </span>
              {[true, false].map((agrees) => (
                <Button
                  key={String(agrees)}
                  size="xs"
                  variant={
                    result.human_agrees === agrees ? "default" : "outline"
                  }
                  aria-pressed={result.human_agrees === agrees}
                  disabled={label.isPending}
                  onClick={() =>
                    label.mutate({
                      caseId: result.case_id,
                      agrees: result.human_agrees === agrees ? null : agrees,
                    })
                  }
                >
                  {agrees ? "Agree" : "Disagree"}
                </Button>
              ))}
            </div>
          )}
          <Rerun
            {...rerun}
            caseId={result.case_id}
            kind={result.rerunnable}
            latest={result.rerun}
          />
        </li>
      ))}
      {notRun.map((missing) => (
        <li
          key={missing.case_id}
          className="space-y-2 rounded-lg border bg-background p-4"
        >
          <p className="flex flex-wrap items-center gap-2 text-sm font-medium">
            <Badge variant="outline">Not run</Badge>
            <span className="min-w-0 wrap-anywhere">
              {missing.question ?? "This question was removed."}
            </span>
          </p>
          <Rerun
            {...rerun}
            caseId={missing.case_id}
            kind={missing.rerunnable}
            latest={missing.rerun}
          />
        </li>
      ))}
    </ul>
  );
}

// Model output and document text: shown as text, never as markup.
function Answer({ result }: { result: Result }) {
  return (
    <dl className="space-y-1 text-sm wrap-anywhere">
      {result.answer !== null && (
        <div>
          <dt className="inline text-muted-foreground">
            {result.outcome === "cannot_answer" ? "Refused: " : "Answered: "}
          </dt>
          <dd className="inline whitespace-pre-wrap">{result.answer}</dd>
        </div>
      )}
      <div>
        <dt className="inline text-muted-foreground">Expected: </dt>
        <dd className="inline">
          {result.expected === "cannot_answer"
            ? "a refusal"
            : result.reference_answer}
        </dd>
      </div>
      {result.judge_reason && (
        <p className="text-destructive">{result.judge_reason}</p>
      )}
    </dl>
  );
}
