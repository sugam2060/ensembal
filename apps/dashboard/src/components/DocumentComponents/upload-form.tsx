"use client";

import { useRef, useState } from "react";
import { toast } from "sonner";

import { uploadDocument } from "@/app/actions/document";
import { SubmitButton } from "@/components/shared/submit-button";
import { Input } from "@/components/ui/input";
import { useApiMutation } from "@/hooks/use-api-mutation";
import { queryKeys } from "@/lib/query/keys";
import { fileSchema } from "@/types/document/document";

type Props = { tenantId: string; assistantId: string };

export function UploadForm({ tenantId, assistantId }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const upload = useApiMutation(
    (form: FormData) => uploadDocument(tenantId, assistantId, form),
    {
      invalidate: queryKeys.documents(tenantId, assistantId),
      onSuccess: ({ queued }) => {
        toast.success(queued ? "Uploaded. Processing has started." : "This file is already here.");
        if (input.current) input.current.value = "";
      },
    },
  );

  function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const file = input.current?.files?.[0];
    const checked = fileSchema.safeParse(file);
    setProblem(checked.success ? null : (checked.error.issues[0]?.message ?? "Choose a PDF file"));
    if (!checked.success) return;
    const form = new FormData();
    form.append("file", checked.data);
    upload.mutate(form);
  }

  return (
    <form noValidate onSubmit={submit} className="border-b px-6 py-4">
      <label htmlFor="file" className="text-sm font-medium">
        Upload a PDF
      </label>
      <div className="mt-2 flex flex-wrap items-center gap-3">
        <Input
          ref={input}
          id="file"
          type="file"
          accept="application/pdf,.pdf"
          className="h-9 max-w-sm"
          aria-invalid={problem !== null}
          aria-describedby="file-hint"
        />
        <SubmitButton pending={upload.isPending}>Upload</SubmitButton>
      </div>
      <p id="file-hint" className="mt-2 text-xs text-muted-foreground">
        Up to 20 MB and 500 pages. Reading costs 1.25 credits a page. A file with the same name
        updates the earlier one, and only changed pages are read again.
      </p>
      {problem && (
        <p role="alert" className="mt-1 text-sm text-destructive">
          {problem}
        </p>
      )}
    </form>
  );
}
