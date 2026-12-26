import Link from "next/link";

import { apiPath, read, type Workspace } from "@/lib/api";
import { requireSession } from "@/lib/session";

type Props = PageProps<"/accounts/[tenantId]/workspaces/[workspaceId]">;

export default async function WorkspacePage({ params }: Props) {
  const { tenantId, workspaceId } = await params;
  await requireSession();
  const workspace = await read<Workspace>(
    apiPath`/v1/tenants/${tenantId}/assistants/${workspaceId}`,
  );
  return (
    <>
      <Link href={`/accounts/${tenantId}`}>Back</Link>
      <h1>{workspace.name}</h1>
      <p>You {workspace.can_edit ? "can edit this workspace" : "have read-only access"}.</p>
    </>
  );
}
