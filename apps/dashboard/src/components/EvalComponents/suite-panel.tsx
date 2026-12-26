"use client";

import { CaseSection } from "@/components/EvalComponents/case-section";
import { RunSection } from "@/components/EvalComponents/run-section";
import type { PanelProps } from "@/components/EvalComponents/types";

export function SuitePanel(props: PanelProps) {
  return (
    <>
      <p className="px-6 pt-3 text-sm text-muted-foreground">
        {props.suite === "rag"
          ? "Does the search find the right passages?"
          : "Does the assistant answer correctly, stay with its sources and refuse when it should?"}
      </p>
      <CaseSection {...props} />
      <RunSection {...props} />
    </>
  );
}
