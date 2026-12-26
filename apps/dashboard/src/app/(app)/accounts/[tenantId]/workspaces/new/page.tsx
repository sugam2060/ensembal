import { notFound } from "next/navigation";

import { PageHeader } from "@/components/shared/page-header";
import { CreateWorkspaceForm } from "@/components/WorkspaceComponents/create-workspace-form";
import { read } from "@/lib/api";
import { apiPath } from "@/lib/api-path";
import { requireSession } from "@/lib/session";
import { accountSchema } from "@/types/account/account";
import { modelListSchema } from "@/types/model/model";

export default async function NewWorkspace({
  params,
}: PageProps<"/accounts/[tenantId]/workspaces/new">) {
  const { tenantId } = await params;
  await requireSession();
  const account = await read(apiPath`/v1/tenants/${tenantId}`, accountSchema);
  if (account.role === "member") notFound(); // the API refuses them too
  const models = await read("/v1/models", modelListSchema);
  return (
    <>
      <PageHeader title="New assistant" description="Each assistant has its own documents." />
      <CreateWorkspaceForm tenantId={account.id} models={models} />
    </>
  );
}
