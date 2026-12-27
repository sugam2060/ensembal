"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { LuPower, LuRocket } from "react-icons/lu";

import { publishAssistant, restoreVersion, unpublishAssistant } from "@/app/actions/publishing";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { LoadError } from "@/components/shared/query-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useApiMutation } from "@/hooks/use-api-mutation";
import { getJson } from "@/lib/query/get-json";
import { queryKeys } from "@/lib/query/keys";
import { publishStatusSchema } from "@/types/publishing/publishing";

type Props = { tenantId: string; assistantId: string; canEdit: boolean };

const SUITES = { rag: "Retrieval (RAG)", agent: "Agent" };
// UTC, so the server and the browser write the same date.
const day = (iso: string) =>
  new Date(iso).toLocaleDateString("en-GB", {
    dateStyle: "medium",
    timeZone: "UTC",
  });

export function PublishPanel({ tenantId, assistantId, canEdit }: Props) {
  const key = queryKeys.publishing(tenantId, assistantId);
  const target = { tenantId, assistantId };
  const status = useQuery({
    queryKey: key,
    queryFn: () =>
      getJson(`/v1/tenants/${tenantId}/assistants/${assistantId}/publishing`, publishStatusSchema),
  });
  const queryClient = useQueryClient();
  const publish = useApiMutation(publishAssistant, {
    success: "Published",
    invalidate: key,
    // Publishing makes the widget's key, so that panel has to look again.
    onSuccess: () =>
      void queryClient.invalidateQueries({
        queryKey: queryKeys.widget(tenantId, assistantId),
      }),
  });
  const restore = useApiMutation(restoreVersion, {
    success: "Version restored",
    invalidate: key,
  });
  const off = useApiMutation(unpublishAssistant, {
    success: "Turned off",
    invalidate: key,
  });
  const busy = publish.isPending || restore.isPending || off.isPending;

  if (status.isPending) return <Skeleton className="m-6 h-24" />;
  if (status.isError) return <LoadError onRetry={() => void status.refetch()} />;
  const { ready, checks, live, versions } = status.data;
  const warnings = checks.flatMap((check) =>
    check.warnings.map((warning) => `${SUITES[check.suite]}: ${warning}`),
  );
  const publishButton = (
    <Button
      disabled={busy}
      onClick={warnings.length ? undefined : () => publish.mutate(target)}
    >
      <LuRocket aria-hidden="true" />
      {publish.isPending ? "Publishing…" : "Publish"}
    </Button>
  );

  return (
    <section className="space-y-4 border-b p-6" aria-labelledby="publish-heading">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 id="publish-heading" className="flex items-center gap-2 font-medium">
            Publishing
            <Badge variant={live ? "default" : "secondary"}>
              {live ? `Version ${live.number} is live` : "Not published"}
            </Badge>
          </h2>
          <p className="text-sm text-muted-foreground">Visitors get the published version.</p>
        </div>
        {canEdit && (
          <div className="flex gap-2">
            {live && (
              <ConfirmDialog
                trigger={
                  <Button variant="outline" disabled={busy}>
                    <LuPower aria-hidden="true" />
                    Turn off
                  </Button>
                }
                title="Turn this assistant off?"
                description="Visitors stop getting answers at once. You can restore a version at any time."
                confirm="Turn off"
                onConfirm={() => off.mutate(target)}
              />
            )}
            {ready && warnings.length === 0 && publishButton}
            {ready && warnings.length > 0 && (
              <ConfirmDialog
                trigger={publishButton}
                title="Publish with warnings?"
                description={`Visitors may get wrong answers. ${warnings.join(". ")}.`}
                confirm="Publish anyway"
                onConfirm={() => publish.mutate(target)}
              />
            )}
          </div>
        )}
      </div>

      {!ready && (
        <div className="rounded-lg border bg-muted/40 p-4 text-sm">
          <p className="font-medium">To publish the draft, run both evals:</p>
          <ul className="mt-2 space-y-1">
            {checks.map((check) => (
              <li key={check.suite}>
                <span className="font-medium">{SUITES[check.suite]}: </span>
                <span className="text-muted-foreground">
                  {check.problems.length ? check.problems.join(", ") : "run"}
                </span>
              </li>
            ))}
          </ul>
          <Button asChild variant="link" className="mt-1 h-auto p-0">
            <Link href={`/accounts/${tenantId}/evals/${assistantId}`}>Open evals</Link>
          </Button>
        </div>
      )}

      {warnings.length > 0 && (
        <div className="rounded-lg border border-destructive/40 p-4 text-sm">
          <p className="font-medium">Warnings. You can still publish:</p>
          <ul className="mt-2 space-y-1 text-muted-foreground">
            {warnings.map((warning) => (
              <li key={warning}>{warning}</li>
            ))}
          </ul>
          <Button asChild variant="link" className="mt-1 h-auto p-0">
            <Link href={`/accounts/${tenantId}/evals/${assistantId}`}>Open evals</Link>
          </Button>
        </div>
      )}

      {versions.length > 0 && (
        <ul className="divide-y rounded-lg border text-sm" aria-label="Published versions">
          {versions.map((version) => (
            <li key={version.id} className="flex items-center justify-between gap-3 px-4 py-2">
              <span>
                Version {version.number}
                <span className="text-muted-foreground">
                  {" "}
                  · {version.model} · {day(version.published_at)}
                </span>
              </span>
              {version.is_live ? (
                <Badge variant="secondary">Live</Badge>
              ) : (
                canEdit && (
                  <ConfirmDialog
                    trigger={
                      <Button variant="ghost" size="sm" disabled={busy}>
                        Restore
                      </Button>
                    }
                    title={`Make version ${version.number} live?`}
                    description="Visitors get this version at once. Documents deleted since then stay deleted."
                    confirm="Restore"
                    onConfirm={() => restore.mutate({ ...target, versionId: version.id })}
                  />
                )
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
