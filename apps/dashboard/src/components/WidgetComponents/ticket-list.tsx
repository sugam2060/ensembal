"use client";

import { useQuery } from "@tanstack/react-query";

import { setTicketStatus } from "@/app/actions/widget";
import { LoadError } from "@/components/shared/query-state";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useApiMutation } from "@/hooks/use-api-mutation";
import { getJson } from "@/lib/query/get-json";
import { queryKeys } from "@/lib/query/keys";
import { ticketListSchema } from "@/types/widget/widget";

type Props = { tenantId: string; assistantId: string };

export function TicketList({ tenantId, assistantId }: Props) {
  const key = queryKeys.tickets(tenantId, assistantId);
  const tickets = useQuery({
    queryKey: key,
    queryFn: () =>
      getJson(`/v1/tenants/${tenantId}/assistants/${assistantId}/widget/tickets`, ticketListSchema),
  });
  const update = useApiMutation(setTicketStatus, { invalidate: key });

  return (
    <div className="space-y-2">
      <h3 className="text-sm font-medium">Questions visitors left</h3>
      {tickets.isPending && <Skeleton className="h-12" />}
      {tickets.isError && <LoadError onRetry={() => void tickets.refetch()} />}
      {tickets.data?.length === 0 && <p className="text-sm text-muted-foreground">None yet.</p>}
      {!!tickets.data?.length && (
        <ul className="divide-y rounded-lg border text-sm">
          {tickets.data.map((ticket) => (
            <li key={ticket.id} className="flex items-start justify-between gap-3 px-4 py-2">
              <div className="min-w-0 wrap-anywhere">
                <p className={ticket.status === "closed" ? "text-muted-foreground" : ""}>
                  {ticket.question}
                </p>
                <p className="text-xs text-muted-foreground">
                  <a className="underline" href={`mailto:${encodeURIComponent(ticket.email)}`}>
                    {ticket.email}
                  </a>{" "}
                  · {ticket.created_at.slice(0, 10)}
                </p>
              </div>
              <Button
                variant="ghost"
                size="sm"
                disabled={update.isPending}
                onClick={() =>
                  update.mutate({
                    tenantId,
                    assistantId,
                    ticketId: ticket.id,
                    status: ticket.status === "open" ? "closed" : "open",
                  })
                }
              >
                {ticket.status === "open" ? "Close" : "Reopen"}
              </Button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
