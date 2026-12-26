"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";

import { createWorkspace } from "@/app/actions/workspace";
import { NumberField } from "@/components/shared/number-field";
import { SelectField } from "@/components/shared/select-field";
import { SubmitButton } from "@/components/shared/submit-button";
import { TextField } from "@/components/shared/text-field";
import { TextareaField } from "@/components/shared/textarea-field";
import { Form } from "@/components/ui/form";
import { FormSection } from "@/components/WorkspaceComponents/form-section";
import { ModelField } from "@/components/WorkspaceComponents/model-field";
import { useApiMutation } from "@/hooks/use-api-mutation";
import { queryKeys } from "@/lib/query/keys";
import type { Model } from "@/types/model/model";
import { createWorkspaceSchema, type CreateWorkspaceValues } from "@/types/workspace/workspace";

const DEFAULTS: CreateWorkspaceValues = {
  name: "",
  instructions: "",
  model: "claude-sonnet-5-6", // the API's default (ANSWER_MODEL)
  greeting: "Hi, how can I help?",
  position: "right",
  theme: { primary_color: "#5e6ad2" },
  tuning: { retrieval_top_k: 20, rerank_top_n: 5, effort: "medium", max_answer_tokens: 2048 },
};

type Props = { tenantId: string; models: Model[] };

export function CreateWorkspaceForm({ tenantId, models }: Props) {
  const router = useRouter();
  const form = useForm<CreateWorkspaceValues>({
    resolver: zodResolver(createWorkspaceSchema),
    defaultValues: DEFAULTS,
  });
  const create = useApiMutation(
    (values: CreateWorkspaceValues) => createWorkspace(tenantId, values),
    {
      success: "Assistant created",
      invalidate: queryKeys.workspaces(tenantId),
      onSuccess: ({ id }) => router.push(`/accounts/${tenantId}/workspaces/${id}`),
    },
  );
  return (
    <Form {...form}>
      <form noValidate onSubmit={form.handleSubmit((values) => create.mutate(values))}>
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
          </div>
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
            <SelectField
              control={form.control}
              name="tuning.effort"
              label="Effort"
              options={[
                { value: "low", label: "Low: fastest and cheapest" },
                { value: "medium", label: "Medium" },
                { value: "high", label: "High: most thorough" },
              ]}
            />
            <NumberField
              control={form.control}
              name="tuning.max_answer_tokens"
              label="Longest answer, in tokens"
              hint="1024 to 8192, thinking included"
            />
          </div>
        </FormSection>
        <div className="px-6 py-4">
          <SubmitButton pending={create.isPending}>Create assistant</SubmitButton>
        </div>
      </form>
    </Form>
  );
}
