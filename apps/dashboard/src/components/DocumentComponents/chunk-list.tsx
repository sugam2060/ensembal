"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { ListSkeleton, LoadError } from "@/components/shared/query-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { getJson } from "@/lib/query/get-json";
import { queryKeys } from "@/lib/query/keys";
import { chunkPageSchema } from "@/types/document/document";

const PAGE = 20;

type Props = { tenantId: string; assistantId: string; documentId: string; version: number };

export function ChunkList({ tenantId, assistantId, documentId, version }: Props) {
  const [offset, setOffset] = useState(0);
  const chunks = useQuery({
    queryKey: [...queryKeys.documents(tenantId, assistantId), documentId, version, offset],
    queryFn: () =>
      getJson(
        `/v1/tenants/${tenantId}/assistants/${assistantId}/documents/${documentId}/chunks` +
          `?offset=${offset}&limit=${PAGE}`,
        chunkPageSchema,
      ),
  });
  if (chunks.isPending) return <ListSkeleton />;
  if (chunks.isError) return <LoadError onRetry={() => void chunks.refetch()} />;

  const { total, items } = chunks.data;
  return (
    <div className="border-t bg-muted/30">
      <ol>
        {items.map((chunk) => (
          <li key={chunk.id} className="border-b px-6 py-3">
            <p className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
              <span className="tabular-nums">#{chunk.ordinal + 1}</span>
              <Badge variant="outline">{chunk.kind}</Badge>
              {chunk.page !== null && <span>page {chunk.page}</span>}
              <span className="tabular-nums">about {chunk.token_count} tokens</span>
              {chunk.heading && <span className="truncate">{chunk.heading}</span>}
            </p>
            <p className="mt-1 text-sm break-words whitespace-pre-wrap">{chunk.content}</p>
            <p className="mt-1 font-mono text-[11px] break-all text-muted-foreground">
              {chunk.id} · {chunk.embedding_model}
            </p>
          </li>
        ))}
      </ol>
      <div className="flex items-center justify-between gap-3 px-6 py-2 text-xs text-muted-foreground">
        <span className="tabular-nums">
          {total === 0 ? 0 : offset + 1} to {offset + items.length} of {total} chunks
        </span>
        <span className="flex gap-2">
          <Button
            variant="outline"
            size="sm"
            disabled={offset === 0}
            onClick={() => setOffset(offset - PAGE)}
          >
            Previous
          </Button>
          <Button
            variant="outline"
            size="sm"
            disabled={offset + PAGE >= total}
            onClick={() => setOffset(offset + PAGE)}
          >
            Next
          </Button>
        </span>
      </div>
    </div>
  );
}
