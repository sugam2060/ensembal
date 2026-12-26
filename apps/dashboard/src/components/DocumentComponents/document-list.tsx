"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { LuFileText } from "react-icons/lu";

import { ChunkList } from "@/components/DocumentComponents/chunk-list";
import { DeleteButton } from "@/components/DocumentComponents/delete-button";
import { ReplaceButton } from "@/components/DocumentComponents/replace-button";
import { EmptyState } from "@/components/shared/empty-state";
import { ListSkeleton, LoadError } from "@/components/shared/query-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { getJson } from "@/lib/query/get-json";
import { queryKeys } from "@/lib/query/keys";
import { documentListSchema, FAILURES, type DocumentSummary } from "@/types/document/document";

const LABELS = {
  pending: "Waiting",
  processing: "Processing",
  ready: "Ready",
  failed: "Failed",
} as const;

const working = (document: DocumentSummary) =>
  document.status === "pending" || document.status === "processing";

type Props = { tenantId: string; assistantId: string; canEdit: boolean };

export function DocumentList({ tenantId, assistantId, canEdit }: Props) {
  const [open, setOpen] = useState<string | null>(null);
  const documents = useQuery({
    queryKey: queryKeys.documents(tenantId, assistantId),
    queryFn: () =>
      getJson(
        `/v1/tenants/${tenantId}/assistants/${assistantId}/documents`,
        documentListSchema,
      ),
    // Follow the worker while it is busy, and stop when it is done.
    refetchInterval: (query) => (query.state.data?.some(working) ? 3000 : false),
  });
  if (documents.isPending) return <ListSkeleton />;
  if (documents.isError) return <LoadError onRetry={() => void documents.refetch()} />;
  if (documents.data.length === 0) {
    return (
      <EmptyState icon={LuFileText} title="No documents yet">
        Upload the documents this assistant should answer from.
      </EmptyState>
    );
  }

  return (
    <ul>
      {documents.data.map((document) => (
        <li key={document.id} className="border-b">
          <div className="flex flex-wrap items-center justify-between gap-3 px-6 py-3">
            <div className="min-w-0">
              <p className="truncate text-sm font-medium">{document.title}</p>
              <p className="text-xs text-muted-foreground tabular-nums">
                Version {document.version}
                {document.pages !== null && ` · ${document.pages} pages`}
                {document.status === "ready" && ` · ${document.chunks} chunks`}
              </p>
              {document.status === "failed" && (
                <p className="text-xs text-destructive">
                  {FAILURES[document.error_code ?? "internal"] ?? FAILURES.internal}
                </p>
              )}
            </div>
            <div className="flex items-center gap-2" aria-live="polite">
              <Badge variant={document.status === "failed" ? "destructive" : "secondary"}>
                {LABELS[document.status]}
              </Badge>
              {canEdit && !working(document) && (
                <ReplaceButton
                  tenantId={tenantId}
                  assistantId={assistantId}
                  documentId={document.id}
                  title={document.title}
                />
              )}
              {document.status === "ready" && (
                <Button
                  variant="outline"
                  size="sm"
                  aria-expanded={open === document.id}
                  onClick={() => setOpen(open === document.id ? null : document.id)}
                >
                  {open === document.id ? "Hide chunks" : "View chunks"}
                </Button>
              )}
              {canEdit && (
                <DeleteButton
                  tenantId={tenantId}
                  assistantId={assistantId}
                  documentId={document.id}
                  title={document.title}
                />
              )}
            </div>
          </div>
          {open === document.id && document.status === "ready" && (
            <ChunkList
              tenantId={tenantId}
              assistantId={assistantId}
              documentId={document.id}
              version={document.version}
            />
          )}
        </li>
      ))}
    </ul>
  );
}
