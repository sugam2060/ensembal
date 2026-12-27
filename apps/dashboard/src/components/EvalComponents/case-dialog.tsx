"use client";

import { useState } from "react";
import { LuSparkles } from "react-icons/lu";

import { improveCase, saveCase } from "@/app/actions/eval";
import type { PanelProps } from "@/components/EvalComponents/types";
import { SubmitButton } from "@/components/shared/submit-button";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useApiMutation } from "@/hooks/use-api-mutation";
import {
  caseDraftSchema,
  type CaseDraft,
  type EvalCase,
} from "@/types/eval/eval";

type Props = Pick<PanelProps, "suite" | "target"> & {
  existing?: EvalCase;
  onClose: () => void;
  onSaved: () => void;
};

export function CaseDialog({
  suite,
  target,
  existing,
  onClose,
  onSaved,
}: Props) {
  const [draft, setDraft] = useState<CaseDraft>({
    suite,
    question: existing?.question ?? "",
    expected: existing?.expected ?? "answer",
    reference_answer: existing?.reference_answer ?? "",
    critical: existing?.critical ?? false,
  });
  const set = (change: Partial<CaseDraft>) =>
    setDraft((now) => ({ ...now, ...change }));
  const save = useApiMutation(
    (body: CaseDraft) => saveCase(target, body, existing?.id),
    {
      success: "Saved",
      onSuccess: () => {
        onSaved();
        onClose();
      },
    },
  );
  const improve = useApiMutation((body: CaseDraft) =>
    improveCase(target, body),
  );
  const checked = caseDraftSchema.safeParse(draft);
  const problem = checked.success ? null : checked.error.issues[0]?.message;
  const refuses = draft.expected === "cannot_answer";
  const suggestion = improve.data;

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90svh] overflow-y-auto sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>
            {existing ? "Edit question" : "New question"}
          </DialogTitle>
          <DialogDescription>
            What a visitor asks, and what a good result is.
          </DialogDescription>
        </DialogHeader>
        <form
          noValidate
          className="space-y-4"
          onSubmit={(event) => {
            event.preventDefault();
            if (checked.success) save.mutate(checked.data);
          }}
        >
          <div className="space-y-2">
            <Label htmlFor="case-question">Question</Label>
            <Textarea
              id="case-question"
              rows={2}
              maxLength={2000}
              value={draft.question}
              onChange={(event) => set({ question: event.target.value })}
            />
          </div>
          {suite === "agent" && (
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={refuses}
                onChange={(event) =>
                  set({
                    expected: event.target.checked ? "cannot_answer" : "answer",
                  })
                }
              />
              The assistant should refuse this
            </label>
          )}
          {!refuses && (
            <div className="space-y-2">
              <Label htmlFor="case-answer">Expected answer</Label>
              <Textarea
                id="case-answer"
                rows={4}
                maxLength={4000}
                value={draft.reference_answer ?? ""}
                onChange={(event) =>
                  set({ reference_answer: event.target.value })
                }
              />
            </div>
          )}
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={draft.critical}
              onChange={(event) => set({ critical: event.target.checked })}
            />
            Must pass: a failure is warned about when publishing
          </label>

          {suggestion && (
            <div className="space-y-2 rounded-lg border bg-muted/50 p-3 text-sm wrap-anywhere">
              <p className="font-medium">Suggestion</p>
              <p>{suggestion.question}</p>
              {suggestion.reference_answer && (
                <p className="text-muted-foreground">
                  {suggestion.reference_answer}
                </p>
              )}
              <div className="flex gap-2">
                <Button
                  type="button"
                  size="sm"
                  onClick={() => {
                    set({
                      question: suggestion.question,
                      reference_answer:
                        suggestion.reference_answer ?? draft.reference_answer,
                    });
                    improve.reset();
                  }}
                >
                  Use it
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  onClick={() => improve.reset()}
                >
                  Keep mine
                </Button>
              </div>
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-2">
            <Button
              type="button"
              variant="outline"
              disabled={!draft.question.trim() || improve.isPending}
              onClick={() => improve.mutate(draft)}
            >
              <LuSparkles aria-hidden="true" />
              {improve.isPending ? "Improving…" : "Improve with AI"}
            </Button>
            <SubmitButton
              pending={save.isPending}
              disabled={!checked.success || save.isPending}
            >
              Save
            </SubmitButton>
          </div>
          <p className="text-xs text-muted-foreground">
            {problem ?? "Improving uses this assistant's credit."}
          </p>
        </form>
      </DialogContent>
    </Dialog>
  );
}
