import { LuCheck } from "react-icons/lu";

import { cn } from "@/lib/utils";

/** `current` counts from 0. */
export function Stepper({ steps, current }: { steps: string[]; current: number }) {
  return (
    <ol className="flex items-center gap-3">
      {steps.map((step, index) => (
        <li
          key={step}
          aria-current={index === current ? "step" : undefined}
          className={cn("flex items-center gap-2 text-sm", index > 0 && "flex-1")}
        >
          {index > 0 && (
            <span
              aria-hidden="true"
              className={cn("mr-1 h-px flex-1", index <= current ? "bg-primary" : "bg-border")}
            />
          )}
          <span
            className={cn(
              "grid size-5 place-items-center rounded-full border text-xs",
              index <= current
                ? "border-primary bg-primary text-primary-foreground"
                : "text-muted-foreground",
            )}
          >
            {index < current ? <LuCheck className="size-3" aria-label="Done" /> : index + 1}
          </span>
          <span className={index === current ? "font-medium" : "text-muted-foreground"}>{step}</span>
        </li>
      ))}
    </ol>
  );
}
