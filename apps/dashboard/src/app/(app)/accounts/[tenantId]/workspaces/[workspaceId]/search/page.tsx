import Link from "next/link";
import { notFound } from "next/navigation";
import { LuArrowLeft } from "react-icons/lu";

import { SearchForm } from "@/components/SearchComponents/search-form";
import { PageHeader } from "@/components/shared/page-header";
import { Button } from "@/components/ui/button";
import { read } from "@/lib/api";
import { apiPath } from "@/lib/api-path";
import { requireSession } from "@/lib/session";
import { workspaceDetailSchema } from "@/types/workspace/workspace";

type Props = PageProps<"/accounts/[tenantId]/workspaces/[workspaceId]/search">;

export default async function TestSearch({ params }: Props) {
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
        title="Test search"
        description={`The passages ${workspace.name} would answer from.`}
        action={
          <Button asChild variant="ghost">
            <Link href={`/accounts/${tenantId}/workspaces/${workspaceId}`}>
              <LuArrowLeft aria-hidden="true" />
              Back to assistant
            </Link>
          </Button>
        }
      />
      <SearchForm tenantId={tenantId} assistantId={workspaceId} />
    </>
  );
}
