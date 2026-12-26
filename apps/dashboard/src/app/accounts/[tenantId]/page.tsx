import Link from "next/link";

import { apiPath, read, type Account, type Workspace } from "@/lib/api";
import { requireSession } from "@/lib/session";

export default async function AccountPage({ params }: PageProps<"/accounts/[tenantId]">) {
  const { tenantId } = await params;
  await requireSession();
  const account = await read<Account>(apiPath`/v1/tenants/${tenantId}`);
  const workspaces = await read<Workspace[]>(apiPath`/v1/tenants/${tenantId}/assistants`);
  return (
    <>
      <h1>{account.name}</h1>
      <p>Your role: {account.role}</p>
      {account.role !== "member" && <Link href={`/accounts/${account.id}/members`}>Members</Link>}
      <h2>Workspaces</h2>
      {workspaces.length === 0 && <p>No workspaces to show.</p>}
      <ul>
        {workspaces.map((workspace) => (
          <li key={workspace.id}>
            <Link href={`/accounts/${account.id}/workspaces/${workspace.id}`}>{workspace.name}</Link>{" "}
            ({workspace.can_edit ? "can edit" : "read only"})
          </li>
        ))}
      </ul>
    </>
  );
}
