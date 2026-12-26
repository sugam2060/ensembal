"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { LuFlaskConical, LuPencil, LuPlus, LuTrash2 } from "react-icons/lu";

import { approveCases, removeCase } from "@/app/actions/eval";
import { CaseDialog } from "@/components/EvalComponents/case-dialog";
import { GenerateDialog } from "@/components/EvalComponents/generate-dialog";
import { heading, type PanelProps } from "@/components/EvalComponents/types";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { EmptyState } from "@/components/shared/empty-state";
import { ListSkeleton, LoadError } from "@/components/shared/query-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useApiMutation } from "@/hooks/use-api-mutation";
import { getJson } from "@/lib/query/get-json";
import { queryKeys } from "@/lib/query/keys";
import { caseListSchema, type EvalCase } from "@/types/eval/eval";

export function CaseSection(props: PanelProps) {
  const { suite, target, canEdit } = props;
  const { tenantId, assistantId } = target;
  const key = queryKeys.evals(tenantId, assistantId, "cases", suite);
  const queryClient = useQueryClient();
  const list = useQuery({
    queryKey: key,
    queryFn: () =>
      getJson(
        `/v1/tenants/${tenantId}/assistants/${assistantId}/evals/cases?suite=${suite}`,
        caseListSchema,
      ),
  });
  // The dialog that is open: a new case, or the one being edited.
  const [editing, setEditing] = useState<EvalCase | "new" | null>(null);
  const changed = () => void queryClient.invalidateQueries({ queryKey: key });
  const approve = useApiMutation((ids: string[]) => approveCases(target, ids), {
    success: "Approved",
    invalidate: key,
  });
  const remove = useApiMutation((id: string) => removeCase(target, id), {
    success: "Removed",
    invalidate: key,
  });

  if (list.isPending) return <ListSkeleton />;
  if (list.isError) return <LoadError onRetry={() => void list.refetch()} />;

  const { cases, max_cases, max_per_request } = list.data;
  const drafts = cases.filter((c) => c.status === "draft");
  const room = max_cases - cases.length;

  return (
    <section aria-label="Test questions">
      <div
        className={`${heading} flex flex-wrap items-center justify-between gap-2`}
      >
        <h2>
          Test questions: {cases.length} of {max_cases},{" "}
          {cases.length - drafts.length} approved
        </h2>
        {canEdit && (
          <div className="flex flex-wrap gap-2">
            {drafts.length > 0 && (
              <Button
                size="sm"
                variant="outline"
                disabled={approve.isPending}
                onClick={() => approve.mutate(drafts.map((c) => c.id))}
              >
                {drafts.length === 1
                  ? "Approve 1 draft"
                  : `Approve all ${drafts.length} drafts`}
              </Button>
            )}
            <Button
              size="sm"
              variant="outline"
              disabled={!room}
              onClick={() => setEditing("new")}
            >
              <LuPlus aria-hidden="true" />
              Write one
            </Button>
            <GenerateDialog
              {...props}
              room={room}
              perRequest={max_per_request}
              onDone={changed}
            />
          </div>
        )}
      </div>

      {cases.length === 0 ? (
        <EmptyState icon={LuFlaskConical} title="No test questions yet">
          Write your own, or generate them from the documents.
        </EmptyState>
      ) : (
        <ul className="max-h-[28rem] overflow-y-auto">
          {cases.map((item) => (
            <li
              key={item.id}
              className="flex items-start justify-between gap-3 border-b px-6 py-3"
            >
              <div className="min-w-0 space-y-1">
                <p className="text-sm font-medium wrap-anywhere">
                  {item.question}
                </p>
                <p className="line-clamp-2 text-sm wrap-anywhere text-muted-foreground">
                  {item.expected === "cannot_answer"
                    ? "Should refuse"
                    : item.reference_answer}
                </p>
                <div className="flex flex-wrap gap-1">
                  {item.status === "draft" && (
                    <Badge variant="outline">Draft</Badge>
                  )}
                  {item.critical && (
                    <Badge variant="destructive">Must pass</Badge>
                  )}
                  {item.category && (
                    <Badge variant="secondary">
                      {item.category.replaceAll("_", " ")}
                    </Badge>
                  )}
                </div>
              </div>
              {canEdit && (
                <div className="flex shrink-0 gap-1">
                  {item.status === "draft" && (
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={approve.isPending}
                      onClick={() => approve.mutate([item.id])}
                    >
                      Approve
                    </Button>
                  )}
                  <Button
                    size="icon-sm"
                    variant="ghost"
                    aria-label={`Edit: ${item.question}`}
                    onClick={() => setEditing(item)}
                  >
                    <LuPencil aria-hidden="true" />
                  </Button>
                  <ConfirmDialog
                    title="Remove this question?"
                    description="Past results keep it. It is left out of new runs."
                    subject={item.question}
                    confirm="Remove"
                    icon={<LuTrash2 aria-hidden="true" />}
                    onConfirm={() => remove.mutate(item.id)}
                    trigger={
                      <Button
                        size="icon-sm"
                        variant="ghost"
                        className="text-destructive"
                        aria-label={`Remove: ${item.question}`}
                      >
                        <LuTrash2 aria-hidden="true" />
                      </Button>
                    }
                  />
                </div>
              )}
            </li>
          ))}
        </ul>
      )}

      {editing && (
        <CaseDialog
          suite={suite}
          target={target}
          existing={editing === "new" ? undefined : editing}
          onClose={() => setEditing(null)}
          onSaved={changed}
        />
      )}
    </section>
  );
}
