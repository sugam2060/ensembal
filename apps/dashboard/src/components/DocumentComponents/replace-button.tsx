"use client";

import { useRef } from "react";
import { toast } from "sonner";

import { replaceDocument } from "@/app/actions/document";
import { SubmitButton } from "@/components/shared/submit-button";
import { useApiMutation } from "@/hooks/use-api-mutation";
import { queryKeys } from "@/lib/query/keys";
import { fileSchema } from "@/types/document/document";

type Props = { tenantId: string; assistantId: string; documentId: string; title: string };

/** A newer file for one document, whatever it is called. */
export function ReplaceButton({ tenantId, assistantId, documentId, title }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const replace = useApiMutation(
    (form: FormData) => replaceDocument(tenantId, assistantId, documentId, form),
    {
      invalidate: queryKeys.documents(tenantId, assistantId),
      onSuccess: ({ queued }) => {
        toast.success(
          queued ? "Uploaded. Only changed pages are read again." : "This file is already here.",
        );
      },
    },
  );

  function choose(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = ""; // so that the same file can be chosen again
    if (!file) return;
    const checked = fileSchema.safeParse(file);
    if (!checked.success) {
      toast.error(checked.error.issues[0]?.message ?? "Choose a PDF file");
      return;
    }
    const form = new FormData();
    form.append("file", checked.data);
    replace.mutate(form);
  }

  return (
    <>
      <input
        ref={input}
        type="file"
        accept="application/pdf,.pdf"
        className="hidden"
        onChange={choose}
      />
      <SubmitButton
        type="button"
        variant="outline"
        size="sm"
        pending={replace.isPending}
        aria-label={`Replace ${title}`}
        onClick={() => input.current?.click()}
      >
        Replace
      </SubmitButton>
    </>
  );
}
