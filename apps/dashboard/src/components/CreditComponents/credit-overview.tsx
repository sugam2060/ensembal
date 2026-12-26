"use client";

import { useQuery } from "@tanstack/react-query";

import { AllocateForm } from "@/components/CreditComponents/allocate-form";
import { ListSkeleton, LoadError } from "@/components/shared/query-state";
import { getJson } from "@/lib/query/get-json";
import { queryKeys } from "@/lib/query/keys";
import { creditOverviewSchema, formatCredits } from "@/types/credit/credit";

const heading = "border-b px-6 pt-8 pb-2 text-xs font-medium text-muted-foreground";

export function CreditOverview({ tenantId }: { tenantId: string }) {
  const overview = useQuery({
    queryKey: queryKeys.credits(tenantId),
    queryFn: () => getJson(`/v1/tenants/${tenantId}/credits`, creditOverviewSchema),
  });
  if (overview.isPending) return <ListSkeleton />;
  if (overview.isError) return <LoadError onRetry={() => void overview.refetch()} />;

  const data = overview.data;
  const credits = (nanos: number) => formatCredits(nanos, data.credit_nanos);
  const totals = [
    ["Balance", data.balance_nanos],
    ["Allocated to assistants", data.allocated_nanos],
    ["Unallocated", data.unallocated_nanos],
  ] as const;

  return (
    <>
      <dl className="flex flex-wrap gap-x-12 gap-y-3 border-b px-6 py-4">
        {totals.map(([label, nanos]) => (
          <div key={label}>
            <dt className="text-xs text-muted-foreground">{label}</dt>
            <dd className="text-2xl font-semibold tabular-nums">{credits(nanos)}</dd>
          </div>
        ))}
      </dl>
      {data.balance_nanos <= 0 && (
        <p className="border-b px-6 py-3 text-sm text-muted-foreground">
          This account has no credit, so no AI feature will run. Credit is added by the operator.
        </p>
      )}

      <h2 className={heading}>Assistants</h2>
      {data.assistants.length === 0 ? (
        <p className="px-6 py-4 text-sm text-muted-foreground">No assistants yet.</p>
      ) : (
        <ul>
          {data.assistants.map((assistant) => (
            <li
              key={assistant.assistant_id}
              className="flex flex-wrap items-center justify-between gap-3 border-b px-6 py-3"
            >
              <div className="min-w-0">
                <p className="truncate text-sm font-medium">{assistant.name}</p>
                <p className="text-xs text-muted-foreground tabular-nums">
                  {credits(assistant.balance_nanos - assistant.held_nanos)} available
                  {assistant.held_nanos > 0 && `, ${credits(assistant.held_nanos)} held`}
                  {`, ${credits(assistant.spent_nanos)} spent`}
                </p>
              </div>
              <AllocateForm
                tenantId={tenantId}
                assistantId={assistant.assistant_id}
                name={assistant.name}
                creditNanos={data.credit_nanos}
              />
            </li>
          ))}
        </ul>
      )}

      <h2 className={heading}>Recent usage</h2>
      {data.recent.length === 0 ? (
        <p className="px-6 py-4 text-sm text-muted-foreground">No AI calls yet.</p>
      ) : (
        <ul>
          {data.recent.map((call) => (
            <li key={call.id} className="flex flex-wrap justify-between gap-2 border-b px-6 py-2">
              <p className="text-sm">
                {call.assistant_name ?? "Deleted assistant"}
                <span className="text-muted-foreground">
                  {` · ${call.purpose.replace("_", " ")} · ${call.model}`}
                </span>
              </p>
              <p className="text-sm text-muted-foreground tabular-nums">
                {call.cost_nanos === null ? "in progress" : `${credits(call.cost_nanos)} credits`}
                {` · ${new Date(call.created_at).toISOString().slice(0, 16).replace("T", " ")} UTC`}
              </p>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
