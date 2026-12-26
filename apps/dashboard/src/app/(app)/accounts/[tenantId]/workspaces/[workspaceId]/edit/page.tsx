import { notFound } from "next/navigation";

import { PageHeader } from "@/components/shared/page-header";
import { EditWorkspaceForm } from "@/components/WorkspaceComponents/edit-workspace-form";
import { read } from "@/lib/api";
import { apiPath } from "@/lib/api-path";
import { requireSession } from "@/lib/session";
import { modelListSchema } from "@/types/model/model";
import { MAX_SUGGESTIONS, workspaceDetailSchema } from "@/types/workspace/workspace";

type Props = PageProps<"/accounts/[tenantId]/workspaces/[workspaceId]/edit">;

export default async function EditAssistant({ params }: Props) {
  const { tenantId, workspaceId } = await params;
  await requireSession();
  const workspace = await read(
    apiPath`/v1/tenants/${tenantId}/assistants/${workspaceId}`,
    workspaceDetailSchema,
  );
  const { draft } = workspace;
  if (!workspace.can_edit || !draft) notFound(); // the API refuses them too
  const models = await read("/v1/models", modelListSchema);
  return (
    <>
      <PageHeader
        title={`Edit ${workspace.name}`}
        description="Changes go to the draft. How documents are processed was set when it was created."
      />
      <EditWorkspaceForm
        tenantId={tenantId}
        workspaceId={workspaceId}
        models={models}
        values={{
          name: workspace.name,
          instructions: draft.instructions,
          model: draft.model,
          greeting: workspace.greeting,
          position: workspace.position,
          theme: {
            ...workspace.theme,
            // One box for each, filled or not.
            suggestions: Array.from(
              { length: MAX_SUGGESTIONS },
              (_, index) => workspace.theme.suggestions[index] ?? "",
            ),
          },
          tuning: draft.tuning,
        }}
      />
    </>
  );
}
