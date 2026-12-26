"use client";

import { useState, type FormEvent } from "react";

import { transferCredit } from "@/app/actions/credit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useApiMutation } from "@/hooks/use-api-mutation";
import { queryKeys } from "@/lib/query/keys";

type Props = { tenantId: string; assistantId: string; name: string; creditNanos: number };

/** One amount, given to the assistant or taken back. The API checks what is possible. */
export function AllocateForm({ tenantId, assistantId, name, creditNanos }: Props) {
  const [credits, setCredits] = useState("");
  const transfer = useApiMutation(
    (amountNanos: number) => transferCredit({ tenantId, assistantId, amountNanos }),
    {
      success: "Credit moved",
      invalidate: queryKeys.credits(tenantId),
      onSuccess: () => setCredits(""),
    },
  );
  const amount = Math.round(Number(credits) * creditNanos);
  const usable = Number.isSafeInteger(amount) && amount > 0 && !transfer.isPending;

  function give(event: FormEvent) {
    event.preventDefault();
    if (usable) transfer.mutate(amount);
  }

  return (
    <form onSubmit={give} className="flex items-center gap-2">
      <Input
        type="number"
        min="0"
        step="0.01"
        className="h-8 w-28"
        aria-label={`Credits to move for ${name}`}
        placeholder="Credits"
        value={credits}
        onChange={(event) => setCredits(event.target.value)}
      />
      <Button type="submit" size="sm" disabled={!usable}>
        Allocate
      </Button>
      <Button
        type="button"
        size="sm"
        variant="outline"
        disabled={!usable}
        onClick={() => transfer.mutate(-amount)}
      >
        Take back
      </Button>
    </form>
  );
}
