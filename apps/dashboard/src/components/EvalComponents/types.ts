import type { Suite } from "@/types/eval/eval";
import type { Model } from "@/types/model/model";

export type PanelProps = {
  suite: Suite;
  target: { tenantId: string; assistantId: string };
  canEdit: boolean;
  models: Model[];
  draftModel: string | null;
};

export const heading =
  "border-b px-6 pt-6 pb-2 text-xs font-medium text-muted-foreground";

export const credits = (nanos: number, creditNanos: number) =>
  (nanos / creditNanos).toFixed(2);
