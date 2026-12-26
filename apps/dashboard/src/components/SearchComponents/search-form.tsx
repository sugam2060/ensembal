"use client";

import { useState } from "react";

import { searchDocuments } from "@/app/actions/search";
import { SearchResults } from "@/components/SearchComponents/search-results";
import { SubmitButton } from "@/components/shared/submit-button";
import { Textarea } from "@/components/ui/textarea";
import { useApiMutation } from "@/hooks/use-api-mutation";
import { questionSchema } from "@/types/search/search";

type Props = { tenantId: string; assistantId: string };

export function SearchForm({ tenantId, assistantId }: Props) {
  const [question, setQuestion] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const search = useApiMutation((asked: string) =>
    searchDocuments(tenantId, assistantId, asked),
  );

  function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const checked = questionSchema.safeParse(question);
    setProblem(
      checked.success
        ? null
        : (checked.error.issues[0]?.message ?? "Ask a question"),
    );
    if (checked.success) search.mutate(checked.data);
  }

  return (
    <>
      <form noValidate onSubmit={submit} className="border-b px-6 py-4">
        <label htmlFor="question" className="text-sm font-medium">
          Question
        </label>
        <Textarea
          id="question"
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          rows={3}
          maxLength={2000}
          className="mt-2"
          aria-invalid={problem !== null}
          aria-describedby="question-hint"
        />
        {problem && (
          <p role="alert" className="mt-1 text-sm text-destructive">
            {problem}
          </p>
        )}
        <p id="question-hint" className="mt-2 text-xs text-muted-foreground">
          Uses this assistant&apos;s credit. It finds passages; it does not
          write an answer.
        </p>
        <SubmitButton pending={search.isPending} className="mt-3">
          Search
        </SubmitButton>
      </form>
      {search.data && <SearchResults result={search.data} />}
    </>
  );
}
