import { notFound } from "next/navigation";

import { OrganizationForm } from "@/components/SettingsComponents/organization-form";
import { PageHeader } from "@/components/shared/page-header";
import { FormSection } from "@/components/WorkspaceComponents/form-section";
import { read } from "@/lib/api";
import { apiPath } from "@/lib/api-path";
import { requireSession } from "@/lib/session";
import { accountDetailSchema } from "@/types/account/account";

export default async function OrganizationSettings({
  params,
}: PageProps<"/accounts/[tenantId]/settings">) {
  const { tenantId } = await params;
  await requireSession();
  const account = await read(apiPath`/v1/tenants/${tenantId}`, accountDetailSchema);
  if (account.role === "member") notFound(); // the API refuses the change too
  return (
    <>
      <PageHeader title="Organization settings" />
      <FormSection title="Organization" description="Seen by everyone in it.">
        <OrganizationForm
          tenantId={account.id}
          defaultValues={{ name: account.name, websiteUrl: account.website_url ?? "" }}
        />
      </FormSection>
    </>
  );
}
