import { z } from "zod";

/** Amounts are integer nano-USD; `credit_nanos` says how many make one credit. */
export const creditOverviewSchema = z.object({
  credit_nanos: z.number().int().positive(),
  balance_nanos: z.number().int(),
  allocated_nanos: z.number().int(),
  unallocated_nanos: z.number().int(),
  assistants: z.array(
    z.object({
      assistant_id: z.uuid(),
      name: z.string(),
      balance_nanos: z.number().int(),
      held_nanos: z.number().int(),
      spent_nanos: z.number().int(),
    }),
  ),
  recent: z.array(
    z.object({
      id: z.uuid(),
      assistant_name: z.string().nullable(),
      purpose: z.string(),
      model: z.string(),
      status: z.enum(["held", "settled", "expired"]),
      cost_nanos: z.number().int().nullable(),
      created_at: z.string(),
    }),
  ),
});

export type CreditOverview = z.infer<typeof creditOverviewSchema>;
export type AssistantCredit = CreditOverview["assistants"][number];

export const transferSchema = z.object({
  tenantId: z.uuid(),
  assistantId: z.uuid(),
  amountNanos: z.number().int().refine((value) => value !== 0),
});

export type TransferInput = z.infer<typeof transferSchema>;

export function formatCredits(nanos: number, creditNanos: number): string {
  // Rounded down, so what the page shows as available can always be taken back.
  const credits = Math.floor(nanos / (creditNanos / 100)) / 100;
  if (nanos > 0 && credits === 0) return "less than 0.01";
  return credits.toLocaleString("en-US", { maximumFractionDigits: 2 });
}
