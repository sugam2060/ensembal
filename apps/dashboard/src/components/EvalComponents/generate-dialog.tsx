"use client";

import { useQuery } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { LuLoaderCircle, LuSparkles } from "react-icons/lu";
import { toast } from "sonner";

import { generateCases } from "@/app/actions/eval";
import { ModelSelect } from "@/components/EvalComponents/model-select";
import { credits, type PanelProps } from "@/components/EvalComponents/types";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { getJson } from "@/lib/query/get-json";
import { queryKeys } from "@/lib/query/keys";
import { estimateSchema } from "@/types/eval/eval";

type Props = PanelProps & {
  room: number;
  perRequest: number;
  onDone: () => void;
};

export function GenerateDialog(props: Props) {
  const { suite, target, models, draftModel, room, perRequest, onDone } = props;
  const { tenantId, assistantId } = target;
  const [open, setOpen] = useState(false);
  const [asked, setAsked] = useState("10");
  const [model, setModel] = useState(draftModel ?? "");
  const [written, setWritten] = useState<number | null>(null); // null when not running
  const stop = useRef(false);
  const count = Number(asked);
  const valid = Number.isInteger(count) && count >= 1 && count <= room;

  const estimate = useQuery({
    queryKey: queryKeys.evals(
      tenantId,
      assistantId,
      "generate-estimate",
      model,
      asked,
    ),
    queryFn: () =>
      getJson(
        `/v1/tenants/${tenantId}/assistants/${assistantId}/evals/estimate?` +
          new URLSearchParams({
            suite,
            model,
            judge_model: model,
            generate: asked,
          }).toString(),
        estimateSchema,
      ),
    enabled: open && valid && !!model,
  });

  /** A few at a time: each request is one model call, and what is written is kept. */
  async function generate() {
    stop.current = false;
    let made = 0;
    setWritten(0);
    try {
      // A model's cases can be dropped as unusable, so allow a few extra requests.
      for (let tries = Math.ceil(count / perRequest) + 2; tries > 0; tries--) {
        if (stop.current || made >= count) break;
        const size = Math.min(perRequest, count - made);
        const result = await generateCases(target, suite, size, model);
        if (!result.ok) {
          toast.error(result.error);
          break;
        }
        made += result.data.cases.length;
        setWritten(made);
        onDone();
      }
      if (made > 0) {
        toast.success(`${made} drafts written. Approve the ones you trust.`);
        setOpen(false);
      }
    } catch {
      toast.error("Generating stopped. What was written is kept.");
    } finally {
      setWritten(null);
      onDone();
    }
  }

  const running = written !== null;
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!next) stop.current = true;
        setOpen(next);
      }}
    >
      <DialogTrigger asChild>
        <Button size="sm" disabled={room < 1}>
          <LuSparkles aria-hidden="true" />
          Generate
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Generate edge cases</DialogTitle>
          <DialogDescription>
            Written from your documents, as drafts for you to approve.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-2">
          <Label htmlFor="generate-count">How many (1 to {room})</Label>
          <Input
            id="generate-count"
            type="number"
            min={1}
            max={room}
            value={asked}
            disabled={running}
            onChange={(event) => setAsked(event.target.value)}
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="generate-model">Model</Label>
          <ModelSelect
            id="generate-model"
            models={models}
            value={model}
            onChange={setModel}
          />
        </div>
        <p className="text-sm text-muted-foreground">
          {estimate.data && valid
            ? `About ${credits(estimate.data.generation_nanos, estimate.data.credit_nanos)} credits. ` +
              `${credits(estimate.data.available_nanos, estimate.data.credit_nanos)} available.`
            : "Uses this assistant's credit."}
        </p>
        <Button
          onClick={() => void generate()}
          disabled={!valid || !model || running}
        >
          {running && (
            <LuLoaderCircle className="animate-spin" aria-hidden="true" />
          )}
          {running ? `Written ${written} of ${count}…` : "Generate"}
        </Button>
      </DialogContent>
    </Dialog>
  );
}
