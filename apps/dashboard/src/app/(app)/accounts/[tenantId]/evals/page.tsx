import Link from "next/link";
import { LuChevronRight, LuFlaskConical } from "react-icons/lu";

import { EmptyState } from "@/components/shared/empty-state";
import { PageHeader } from "@/components/shared/page-header";
import { read } from "@/lib/api";
import { apiPath } from "@/lib/api-path";
import { requireSession } from "@/lib/session";
import { workspaceListSchema } from "@/types/workspace/workspace";

export default async function Evals({
  params,
}: PageProps<"/accounts/[tenantId]/evals">) {
  const { tenantId } = await params;
  await requireSession();
  const assistants = await read(
    apiPath`/v1/tenants/${tenantId}/assistants`,
    workspaceListSchema,
  );
  return (
    <>
      <PageHeader title="Evals" description="Choose an assistant to test." />
      {assistants.length === 0 ? (
        <EmptyState icon={LuFlaskConical} title="No assistants to test yet" />
      ) : (
        <ul>
          {assistants.map((assistant) => (
            <li key={assistant.id}>
              <Link
                href={`/accounts/${tenantId}/evals/${assistant.id}`}
                className="flex items-center justify-between gap-3 border-b px-6 py-3 text-sm font-medium hover:bg-muted/50"
              >
                <span className="truncate">{assistant.name}</span>
                <LuChevronRight
                  aria-hidden="true"
                  className="shrink-0 text-muted-foreground"
                />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
