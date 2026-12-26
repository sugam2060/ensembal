import Link from "next/link";
import { LuArrowLeft } from "react-icons/lu";

import { SuitePanel } from "@/components/EvalComponents/suite-panel";
import { PageHeader } from "@/components/shared/page-header";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { read } from "@/lib/api";
import { apiPath } from "@/lib/api-path";
import { requireSession } from "@/lib/session";
import { modelListSchema } from "@/types/model/model";
import { workspaceDetailSchema } from "@/types/workspace/workspace";

type Props = PageProps<"/accounts/[tenantId]/evals/[assistantId]">;

export default async function AssistantEvals({ params }: Props) {
  const { tenantId, assistantId } = await params;
  await requireSession();
  const workspace = await read(
    apiPath`/v1/tenants/${tenantId}/assistants/${assistantId}`,
    workspaceDetailSchema,
  );
  const models = await read("/v1/models", modelListSchema);
  const panel = {
    target: { tenantId, assistantId },
    canEdit: workspace.can_edit,
    models,
    draftModel: workspace.draft?.model ?? null,
  };
  return (
    <>
      <PageHeader
        title={`Evals: ${workspace.name}`}
        description="Test questions and the runs that score them."
        action={
          <Button asChild variant="ghost">
            <Link href={`/accounts/${tenantId}/evals`}>
              <LuArrowLeft aria-hidden="true" />
              All assistants
            </Link>
          </Button>
        }
      />
      <Tabs defaultValue="rag">
        <TabsList className="mx-6 mt-4">
          <TabsTrigger value="rag">RAG</TabsTrigger>
          <TabsTrigger value="agent">Agent</TabsTrigger>
        </TabsList>
        <TabsContent value="rag">
          <SuitePanel suite="rag" {...panel} />
        </TabsContent>
        <TabsContent value="agent">
          <SuitePanel suite="agent" {...panel} />
        </TabsContent>
      </Tabs>
    </>
  );
}
