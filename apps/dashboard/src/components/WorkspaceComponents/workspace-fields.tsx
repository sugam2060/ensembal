"use client";

import type { UseFormReturn } from "react-hook-form";

import { NumberField } from "@/components/shared/number-field";
import { SelectField } from "@/components/shared/select-field";
import { TextField } from "@/components/shared/text-field";
import { TextareaField } from "@/components/shared/textarea-field";
import { FormSection } from "@/components/WorkspaceComponents/form-section";
import { ModelField } from "@/components/WorkspaceComponents/model-field";
import type { Model } from "@/types/model/model";
import {
  CORNERS,
  MAX_SUGGESTIONS,
  MODES,
  type CreateWorkspaceValues,
} from "@/types/workspace/workspace";

type Props = {
  form: UseFormReturn<CreateWorkspaceValues>;
  models: Model[];
  /** How documents are processed: asked once, when the assistant is created. */
  processing?: boolean;
};

const choices = (names: Record<string, string>) =>
  Object.entries(names).map(([value, label]) => ({ value, label }));

export function WorkspaceFields({ form, models, processing = false }: Props) {
  return (
    <>
      <FormSection title="Assistant" description="What it is called and how it should answer.">
        <TextField control={form.control} name="name" label="Name" />
        <ModelField control={form.control} name="model" models={models} />
        <TextareaField
          control={form.control}
          name="instructions"
          label="Instructions"
          rows={6}
          hint="For example: answer only questions about billing, and keep it short."
        />
      </FormSection>
      <FormSection title="Widget" description="How it looks on your website.">
        <TextField control={form.control} name="greeting" label="Greeting" />
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField
            control={form.control}
            name="theme.primary_color"
            label="Primary color"
            type="color"
          />
          <SelectField
            control={form.control}
            name="position"
            label="Position"
            options={[
              { value: "right", label: "Bottom right" },
              { value: "left", label: "Bottom left" },
            ]}
          />
          <SelectField
            control={form.control}
            name="theme.mode"
            label="Light or dark"
            options={choices(MODES)}
          />
          <SelectField
            control={form.control}
            name="theme.corners"
            label="Corners"
            options={choices(CORNERS)}
          />
        </div>
        <TextField control={form.control} name="theme.title" label="Heading of the chat window" />
        {Array.from({ length: MAX_SUGGESTIONS }, (_, index) => (
          <TextField
            key={index}
            control={form.control}
            name={`theme.suggestions.${index}`}
            label={`Suggested question ${index + 1}`}
          />
        ))}
      </FormSection>
      <FormSection
        title="Tuning"
        description="The defaults are a sound start. Evaluation runs will tell you what to change."
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <NumberField
            control={form.control}
            name="tuning.retrieval_top_k"
            label="Passages retrieved"
            hint="1 to 100"
          />
          <NumberField
            control={form.control}
            name="tuning.rerank_top_n"
            label="Passages kept after reranking"
            hint="1 to 20"
          />
          <NumberField
            control={form.control}
            name="tuning.max_answer_words"
            label="Longest answer, in words"
            hint="15 to 1500"
          />
          {processing && (
            <NumberField
              control={form.control}
              name="tuning.chunk_tokens"
              label="Passage size, in tokens"
              hint="100 to 1500. How documents are cut up."
            />
          )}
        </div>
        {processing && (
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" {...form.register("tuning.describe_figures")} />
            Describe figures and diagrams so they can be searched
          </label>
        )}
      </FormSection>
    </>
  );
}
