"use client";

import { LuTrash2 } from "react-icons/lu";

import { deleteDocument } from "@/app/actions/document";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { Button } from "@/components/ui/button";
import { useApiMutation } from "@/hooks/use-api-mutation";
import { queryKeys } from "@/lib/query/keys";

type Props = { tenantId: string; assistantId: string; documentId: string; title: string };

export function DeleteButton({ tenantId, assistantId, documentId, title }: Props) {
  const remove = useApiMutation(deleteDocument, {
    success: "Document deleted",
    invalidate: queryKeys.documents(tenantId, assistantId),
  });
  return (
    <ConfirmDialog
      trigger={
        <Button
          variant="ghost"
          size="icon-sm"
          className="text-destructive hover:bg-destructive/10 hover:text-destructive dark:hover:bg-destructive/20"
          aria-label={`Delete ${title}`}
          disabled={remove.isPending}
        >
          <LuTrash2 aria-hidden="true" />
        </Button>
      }
      icon={<LuTrash2 aria-hidden="true" />}
      title="Delete this document?"
      subject={title}
      description="All its versions, search data and files are removed, and the assistant stops answering from it. This cannot be undone. Credit already spent is not returned."
      confirm="Delete document"
      onConfirm={() => remove.mutate({ tenantId, assistantId, documentId })}
    />
  );
}
