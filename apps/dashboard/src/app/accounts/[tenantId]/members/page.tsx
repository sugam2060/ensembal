import Link from "next/link";

import { changeRole, invite, removeMember, revokeInvitation, setWorkspaceRole } from "@/app/actions";
import { ActionForm } from "@/components/action-form";
import {
  apiPath,
  read,
  type Account,
  type Invitation,
  type Member,
  type Workspace,
  type WorkspaceMember,
} from "@/lib/api";
import { requireSession } from "@/lib/session";

export default async function Members({ params }: PageProps<"/accounts/[tenantId]/members">) {
  const { tenantId } = await params;
  await requireSession();
  const base = apiPath`/v1/tenants/${tenantId}`;
  const account = await read<Account>(base);
  const members = await read<Member[]>(`${base}/members`);
  const invitations = await read<Invitation[]>(`${base}/invitations`);
  const workspaces = await read<Workspace[]>(`${base}/assistants`);
  const access = await Promise.all(
    workspaces.map((w) =>
      read<WorkspaceMember[]>(`${base}${apiPath`/assistants/${w.id}/members`}`),
    ),
  );
  const isOwner = account.role === "owner";
  const tenant = <input type="hidden" name="tenant_id" value={account.id} />;

  return (
    <>
      <Link href={`/accounts/${account.id}`}>Back</Link>
      <h1>Members of {account.name}</h1>
      <ul>
        {members.map((member) => (
          <li key={member.user_id}>
            <strong>{member.name || member.email}</strong> {member.email} ({member.role})
            {member.role === "member" &&
              workspaces.map((workspace, i) => (
                <ActionForm key={workspace.id} action={setWorkspaceRole} submit="Save" inline>
                  {tenant}
                  <input type="hidden" name="assistant_id" value={workspace.id} />
                  <input type="hidden" name="user_id" value={member.user_id} />
                  <RoleSelect
                    name="role"
                    label={workspace.name}
                    value={access[i].find((m) => m.user_id === member.user_id)?.workspace_role}
                  />
                </ActionForm>
              ))}
            {member.role !== "owner" && isOwner && (
              <ActionForm
                action={changeRole}
                submit={member.role === "admin" ? "Make member" : "Make admin"}
                inline
              >
                {tenant}
                <input type="hidden" name="user_id" value={member.user_id} />
                <input type="hidden" name="role" value={member.role === "admin" ? "member" : "admin"} />
              </ActionForm>
            )}
            {(member.role === "member" || (member.role === "admin" && isOwner)) && (
              <ActionForm action={removeMember} submit="Remove" inline>
                {tenant}
                <input type="hidden" name="user_id" value={member.user_id} />
              </ActionForm>
            )}
          </li>
        ))}
      </ul>

      <h2>Invite someone</h2>
      <ActionForm action={invite} submit="Send invitation">
        {tenant}
        <label>
          Email
          <input name="email" type="email" required />
        </label>
        <label>
          Role
          <select name="account_role">
            <option value="member">Member (only the workspaces below)</option>
            {isOwner && <option value="admin">Admin (every workspace)</option>}
          </select>
        </label>
        {workspaces.map((workspace) => (
          <RoleSelect key={workspace.id} name={`workspace:${workspace.id}`} label={workspace.name} />
        ))}
      </ActionForm>

      <h2>Pending invitations</h2>
      {invitations.length === 0 && <p>None.</p>}
      <ul>
        {invitations.map((invitation) => (
          <li key={invitation.id}>
            {invitation.email} ({invitation.account_role})
            {(isOwner || invitation.account_role === "member") && (
              <ActionForm action={revokeInvitation} submit="Revoke" inline>
                {tenant}
                <input type="hidden" name="invitation_id" value={invitation.id} />
              </ActionForm>
            )}
          </li>
        ))}
      </ul>
    </>
  );
}

function RoleSelect({ name, label, value }: { name: string; label: string; value?: string }) {
  return (
    <label>
      {label}
      {/* The key resets the choice when the saved value changes. */}
      <select name={name} defaultValue={value ?? ""} key={value ?? ""}>
        <option value="">No access</option>
        <option value="viewer">Viewer</option>
        <option value="editor">Editor</option>
      </select>
    </label>
  );
}
