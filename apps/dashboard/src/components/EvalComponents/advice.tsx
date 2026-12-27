"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { analyseRun, applyAdvice } from "@/app/actions/eval";
import { credits, type PanelProps } from "@/components/EvalComponents/types";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useApiMutation } from "@/hooks/use-api-mutation";
import { queryKeys } from "@/lib/query/keys";
import type { Advice, Run } from "@/types/eval/eval";

const SETTINGS: Record<string, string> = {
  retrieval_top_k: "Passages searched",
  rerank_top_n: "Passages the model reads",
  max_answer_words: "Longest answer, in words",
};
const FAILED: Record<string, string> = {
  insufficient_credit: "The failures were not analysed: out of credit.",
  interrupted: "The analysis was stopped by a restart.",
  internal: "The failures could not be analysed.",
};

type Props = Pick<PanelProps, "suite" | "target" | "canEdit"> & {
  run: Run;
  advice: Advice | null;
  creditNanos?: number;
  onChanged: () => void;
};

/** What the analysis suggests for a run's failed cases, and applying it. */
export function AdvicePanel(props: Props) {
  const { suite, target, canEdit, run, advice, onChanged } = props;
  const { tenantId, assistantId } = target;
  const queryClient = useQueryClient();
  const changed = () => {
    onChanged();
    void queryClient.invalidateQueries({
      queryKey: queryKeys.evals(tenantId, assistantId, "runs", suite),
    });
  };
  const analyse = useApiMutation(() => analyseRun(target, run.id), {
    onSuccess: changed,
  });
  const active = run.status === "queued" || run.status === "running";
  const ask = (label: string) =>
    canEdit &&
    !active && (
      <Button
        size="xs"
        variant="outline"
        disabled={analyse.isPending}
        onClick={() => analyse.mutate(undefined)}
      >
        {label}
      </Button>
    );

  if (!advice) return <div>{ask("Why did these fail?")}</div>;
  if (advice.status === "queued" || advice.status === "running") {
    return (
      <p className="text-sm text-muted-foreground" role="status">
        Working out why these failed…
      </p>
    );
  }
  if (advice.status === "failed") {
    return (
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <p className="text-destructive">
          {FAILED[advice.error ?? ""] ?? advice.error}
        </p>
        {ask("Try again")}
      </div>
    );
  }
  return (
    <section
      aria-label="Suggested fix"
      className="space-y-3 rounded-lg border bg-background p-4 text-sm wrap-anywhere"
    >
      <h3 className="font-medium">Suggested fix</h3>
      <p>{advice.summary}</p>
      {advice.withheld && (
        <p className="text-muted-foreground">
          New instructions were left out: they contained the test questions or
          their answers, which would pass the test without helping visitors.
        </p>
      )}
      {advice.applied_at ? (
        <p className="text-muted-foreground">
          Applied. The failed cases are tried again below. Start a new run of
          both suites to check the change.
        </p>
      ) : advice.stale ? (
        <div className="flex flex-wrap items-center gap-2">
          <p className="text-muted-foreground">
            The assistant changed since this was written.
          </p>
          {ask("Analyse again")}
        </div>
      ) : advice.instructions === null &&
        Object.keys(advice.tuning).length === 0 ? (
        <p className="text-muted-foreground">
          No change to the settings would fix this. See the reason on each case.
        </p>
      ) : (
        <Apply {...props} advice={advice} onChanged={changed} />
      )}
      {props.creditNanos ? (
        <p className="text-xs text-muted-foreground tabular-nums">
          Analysis: {credits(advice.cost_nanos, props.creditNanos)} credits
        </p>
      ) : null}
    </section>
  );
}

// Model output: shown in a form field and as text, never as markup.
function Apply({
  target,
  canEdit,
  run,
  advice,
  creditNanos,
  onChanged,
}: Props & { advice: Advice }) {
  const [instructions, setInstructions] = useState(
    advice.instructions ?? advice.current_instructions,
  );
  const apply = useApiMutation(
    () =>
      applyAdvice(target, run.id, instructions, {
        ...advice.current_tuning,
        ...advice.tuning,
      }),
    { success: "Applied. Trying the failed cases again", onSuccess: onChanged },
  );

  return (
    <div className="space-y-3">
      {Object.entries(advice.tuning).map(([name, value]) => (
        <p key={name}>
          {SETTINGS[name] ?? name}: {advice.current_tuning[name]} →{" "}
          <span className="font-medium">{value}</span>
        </p>
      ))}
      {advice.instructions !== null && (
        <>
          <details className="text-muted-foreground">
            <summary className="cursor-pointer">Current instructions</summary>
            <p className="mt-1 whitespace-pre-wrap">
              {advice.current_instructions || "None"}
            </p>
          </details>
          <div className="space-y-1">
            <Label htmlFor={`fix-${run.id}`}>New instructions</Label>
            <Textarea
              id={`fix-${run.id}`}
              value={instructions}
              maxLength={20000}
              readOnly={!canEdit}
              rows={6}
              onChange={(event) => setInstructions(event.target.value)}
            />
          </div>
        </>
      )}
      {canEdit && (
        <div className="flex flex-wrap items-center gap-2">
          <Button
            size="sm"
            disabled={apply.isPending || run.rerunning}
            onClick={() => apply.mutate(undefined)}
          >
            Apply and retry failed
          </Button>
          {creditNanos ? (
            <span className="text-xs text-muted-foreground">
              Changes the draft. About{" "}
              {credits(advice.retry_nanos, creditNanos)} credits to retry{" "}
              {advice.retry_cases}.
            </span>
          ) : null}
        </div>
      )}
    </div>
  );
}
