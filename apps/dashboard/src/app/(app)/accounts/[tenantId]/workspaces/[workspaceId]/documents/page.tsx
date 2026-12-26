import Link from "next/link";
import { LuArrowLeft } from "react-icons/lu";

import { DocumentList } from "@/components/DocumentComponents/document-list";
import { UploadForm } from "@/components/DocumentComponents/upload-form";
import { PageHeader } from "@/components/shared/page-header";
import { Button } from "@/components/ui/button";
import { read } from "@/lib/api";
import { apiPath } from "@/lib/api-path";
import { requireSession } from "@/lib/session";
import { workspaceDetailSchema } from "@/types/workspace/workspace";

type Props = PageProps<"/accounts/[tenantId]/workspaces/[workspaceId]/documents">;

export default async function Documents({ params }: Props) {
  const { tenantId, workspaceId } = await params;
  await requireSession();
  const workspace = await read(
    apiPath`/v1/tenants/${tenantId}/assistants/${workspaceId}`,
    workspaceDetailSchema,
  );
  return (
    <>
      <PageHeader
        title="Documents"
        description={`What ${workspace.name} answers from.`}
        action={
          <Button asChild variant="ghost">
            <Link href={`/accounts/${tenantId}/workspaces/${workspaceId}`}>
              <LuArrowLeft aria-hidden="true" />
              Back to assistant
            </Link>
          </Button>
        }
      />
      {workspace.can_edit && <UploadForm tenantId={tenantId} assistantId={workspaceId} />}
      <DocumentList
        tenantId={tenantId}
        assistantId={workspaceId}
        canEdit={workspace.can_edit}
      />
    </>
  );
}
