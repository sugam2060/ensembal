import Link from "next/link";
import { notFound } from "next/navigation";
import { LuArrowLeft } from "react-icons/lu";

import { TestChat } from "@/components/ChatComponents/test-chat";
import { PageHeader } from "@/components/shared/page-header";
import { Button } from "@/components/ui/button";
import { read } from "@/lib/api";
import { apiPath } from "@/lib/api-path";
import { requireSession } from "@/lib/session";
import { workspaceDetailSchema } from "@/types/workspace/workspace";

type Props = PageProps<"/accounts/[tenantId]/workspaces/[workspaceId]/chat">;

export default async function Chat({ params }: Props) {
  const { tenantId, workspaceId } = await params;
  await requireSession();
  const workspace = await read(
    apiPath`/v1/tenants/${tenantId}/assistants/${workspaceId}`,
    workspaceDetailSchema,
  );
  if (!workspace.can_edit) notFound(); // the API refuses them too
  return (
    <>
      <PageHeader
        title="Test chat"
        description={`Talk to ${workspace.name} as a visitor would.`}
        action={
          <Button asChild variant="ghost">
            <Link href={`/accounts/${tenantId}/workspaces/${workspaceId}`}>
              <LuArrowLeft aria-hidden="true" />
              Back to assistant
            </Link>
          </Button>
        }
      />
      <TestChat tenantId={tenantId} assistantId={workspaceId} />
    </>
  );
}
