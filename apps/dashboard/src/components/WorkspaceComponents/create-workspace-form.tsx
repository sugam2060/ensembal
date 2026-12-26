"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";

import { createWorkspace } from "@/app/actions/workspace";
import { SubmitButton } from "@/components/shared/submit-button";
import { Form } from "@/components/ui/form";
import { WorkspaceFields } from "@/components/WorkspaceComponents/workspace-fields";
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
  theme: {
    primary_color: "#5e6ad2",
    mode: "auto",
    corners: "round",
    title: "",
    suggestions: ["", "", ""],
  },
  tuning: {
    retrieval_top_k: 20,
    rerank_top_n: 5,
    max_answer_words: 300,
    chunk_tokens: 400,
    describe_figures: true,
  },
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
        <WorkspaceFields form={form} models={models} processing />
        <div className="px-6 py-4">
          <SubmitButton pending={create.isPending}>Create assistant</SubmitButton>
        </div>
      </form>
    </Form>
  );
}
