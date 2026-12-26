import Link from "next/link";
import { LuArrowLeft } from "react-icons/lu";

import { PageHeader } from "@/components/shared/page-header";
import { Button } from "@/components/ui/button";
import { WorkspaceSettings } from "@/components/WorkspaceComponents/workspace-settings";
import { read } from "@/lib/api";
import { apiPath } from "@/lib/api-path";
import { requireSession } from "@/lib/session";
import { modelListSchema } from "@/types/model/model";
import { workspaceDetailSchema } from "@/types/workspace/workspace";

type Props = PageProps<"/accounts/[tenantId]/workspaces/[workspaceId]">;

export default async function WorkspacePage({ params }: Props) {
  const { tenantId, workspaceId } = await params;
  await requireSession();
  const workspace = await read(
    apiPath`/v1/tenants/${tenantId}/assistants/${workspaceId}`,
    workspaceDetailSchema,
  );
  const models = await read("/v1/models", modelListSchema);
  return (
    <>
      <PageHeader
        title={workspace.name}
        description={workspace.can_edit ? "You can edit this assistant" : "You have read-only access"}
        action={
          <Button asChild variant="ghost">
            <Link href={`/accounts/${tenantId}`}>
              <LuArrowLeft aria-hidden="true" />
              All assistants
            </Link>
          </Button>
        }
      />
      <WorkspaceSettings workspace={workspace} models={models} />
    </>
  );
}
