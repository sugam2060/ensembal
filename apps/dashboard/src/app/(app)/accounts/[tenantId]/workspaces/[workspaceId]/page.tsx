import Link from "next/link";
import { LuArrowLeft, LuBot } from "react-icons/lu";

import { EmptyState } from "@/components/shared/empty-state";
import { PageHeader } from "@/components/shared/page-header";
import { Button } from "@/components/ui/button";
import { read } from "@/lib/api";
import { apiPath } from "@/lib/api-path";
import { requireSession } from "@/lib/session";
import { workspaceSchema } from "@/types/workspace/workspace";

type Props = PageProps<"/accounts/[tenantId]/workspaces/[workspaceId]">;

export default async function WorkspacePage({ params }: Props) {
  const { tenantId, workspaceId } = await params;
  await requireSession();
  const workspace = await read(
    apiPath`/v1/tenants/${tenantId}/assistants/${workspaceId}`,
    workspaceSchema,
  );
  return (
    <>
      <PageHeader
        title={workspace.name}
        description={workspace.can_edit ? "You can edit this workspace" : "You have read-only access"}
        action={
          <Button asChild variant="ghost">
            <Link href={`/accounts/${tenantId}`}>
              <LuArrowLeft aria-hidden="true" />
              All workspaces
            </Link>
          </Button>
        }
      />
      <EmptyState icon={LuBot} title="Nothing to configure yet">
        Instructions, greeting and theme settings are not built yet.
      </EmptyState>
    </>
  );
}
