"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";

import { updateWorkspace } from "@/app/actions/workspace";
import { SubmitButton } from "@/components/shared/submit-button";
import { Button } from "@/components/ui/button";
import { Form } from "@/components/ui/form";
import { WorkspaceFields } from "@/components/WorkspaceComponents/workspace-fields";
import { useApiMutation } from "@/hooks/use-api-mutation";
import { queryKeys } from "@/lib/query/keys";
import type { Model } from "@/types/model/model";
import { createWorkspaceSchema, type CreateWorkspaceValues } from "@/types/workspace/workspace";

type Props = {
  tenantId: string;
  workspaceId: string;
  models: Model[];
  values: CreateWorkspaceValues;
};

export function EditWorkspaceForm({ tenantId, workspaceId, models, values }: Props) {
  const router = useRouter();
  const back = `/accounts/${tenantId}/workspaces/${workspaceId}`;
  const form = useForm<CreateWorkspaceValues>({
    resolver: zodResolver(createWorkspaceSchema),
    defaultValues: values,
  });
  const save = useApiMutation(
    (edited: CreateWorkspaceValues) => updateWorkspace(tenantId, workspaceId, edited),
    {
      success: "Changes saved",
      invalidate: queryKeys.workspaces(tenantId), // the name is in the list
      onSuccess: () => {
        router.push(back);
        router.refresh();
      },
    },
  );
  return (
    <Form {...form}>
      <form noValidate onSubmit={form.handleSubmit((edited) => save.mutate(edited))}>
        <WorkspaceFields form={form} models={models} />
        <div className="flex gap-2 px-6 py-4">
          <SubmitButton pending={save.isPending}>Save changes</SubmitButton>
          <Button asChild variant="ghost" size="lg">
            <Link href={back}>Cancel</Link>
          </Button>
        </div>
      </form>
    </Form>
  );
}
