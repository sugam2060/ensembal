import Link from "next/link";
import { LuArrowLeft, LuFileText, LuMessageSquare, LuPencil, LuSearch } from "react-icons/lu";

import { PublishPanel } from "@/components/PublishComponents/publish-panel";
import { PageHeader } from "@/components/shared/page-header";
import { Button } from "@/components/ui/button";
import { WidgetPanel } from "@/components/WidgetComponents/widget-panel";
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
        description={
          workspace.can_edit ? "You can edit this assistant" : "You have read-only access"
        }
        action={
          <div className="flex gap-2">
            <Button asChild variant="ghost">
              <Link href={`/accounts/${tenantId}`}>
                <LuArrowLeft aria-hidden="true" />
                All assistants
              </Link>
            </Button>
            {workspace.can_edit && workspace.draft && (
              <Button asChild variant="outline">
                <Link href={`/accounts/${tenantId}/workspaces/${workspaceId}/edit`}>
                  <LuPencil aria-hidden="true" />
                  Edit
                </Link>
              </Button>
            )}
            <Button asChild variant="outline">
              <Link href={`/accounts/${tenantId}/workspaces/${workspaceId}/documents`}>
                <LuFileText aria-hidden="true" />
                Documents
              </Link>
            </Button>
            {workspace.can_edit && (
              <Button asChild variant="outline">
                <Link href={`/accounts/${tenantId}/workspaces/${workspaceId}/search`}>
                  <LuSearch aria-hidden="true" />
                  Test search
                </Link>
              </Button>
            )}
            {workspace.can_edit && (
              <Button asChild>
                <Link href={`/accounts/${tenantId}/workspaces/${workspaceId}/chat`}>
                  <LuMessageSquare aria-hidden="true" />
                  Test chat
                </Link>
              </Button>
            )}
          </div>
        }
      />
      <PublishPanel tenantId={tenantId} assistantId={workspaceId} canEdit={workspace.can_edit} />
      <WidgetPanel tenantId={tenantId} assistantId={workspaceId} canEdit={workspace.can_edit} />
      <WorkspaceSettings workspace={workspace} models={models} />
    </>
  );
}
