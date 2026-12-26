"use server";

// Each action only passes the request on. The API decides whether it is allowed.
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { revalidatePath } from "next/cache";

import type { FormState } from "@/components/action-form";
import { apiPath, callApi, type Result } from "@/lib/api";
import { auth } from "@/lib/auth";

const field = (form: FormData, name: string) => String(form.get(name) ?? "").trim();

function done(result: Result<unknown>, message: string): FormState {
  if (!result.ok) return { error: result.error };
  revalidatePath("/", "layout");
  return { message };
}

export async function signOut() {
  await auth.api.signOut({ headers: await headers() });
  redirect("/sign-in");
}

export async function createAccount(_: FormState, form: FormData): Promise<FormState> {
  const result = await callApi<{ id: string }>("POST", "/v1/tenants", {
    name: field(form, "name"),
    website_url: field(form, "website_url") || null,
  });
  if (!result.ok) return { error: result.error };
  redirect(`/accounts/${result.data.id}`);
}

export async function acceptInvitation(_: FormState, form: FormData): Promise<FormState> {
  const result = await callApi<{ tenant_id: string }>("POST", "/v1/invitations/accept", {
    token: field(form, "token"),
  });
  if (!result.ok) return { error: result.error };
  redirect(`/accounts/${result.data.tenant_id}`);
}

export async function invite(_: FormState, form: FormData): Promise<FormState> {
  const accountRole = field(form, "account_role");
  // Each workspace has its own select, named "workspace:<id>".
  const workspaces = [...form.entries()]
    .filter(([name, role]) => name.startsWith("workspace:") && role !== "")
    .map(([name, role]) => ({ assistant_id: name.slice("workspace:".length), role }));
  const result = await callApi(
    "POST",
    apiPath`/v1/tenants/${field(form, "tenant_id")}/invitations`,
    {
      email: field(form, "email"),
      account_role: accountRole,
      workspaces: accountRole === "member" ? workspaces : [],
    },
  );
  return done(result, "Invitation sent.");
}

export async function revokeInvitation(_: FormState, form: FormData): Promise<FormState> {
  const path = apiPath`/v1/tenants/${field(form, "tenant_id")}/invitations/${field(form, "invitation_id")}`;
  return done(await callApi("DELETE", path), "Revoked.");
}

export async function removeMember(_: FormState, form: FormData): Promise<FormState> {
  const path = apiPath`/v1/tenants/${field(form, "tenant_id")}/members/${field(form, "user_id")}`;
  return done(await callApi("DELETE", path), "Removed.");
}

export async function changeRole(_: FormState, form: FormData): Promise<FormState> {
  const path = apiPath`/v1/tenants/${field(form, "tenant_id")}/members/${field(form, "user_id")}`;
  return done(await callApi("PATCH", path, { role: field(form, "role") }), "Role changed.");
}

export async function setWorkspaceRole(_: FormState, form: FormData): Promise<FormState> {
  const path = apiPath`/v1/tenants/${field(form, "tenant_id")}/assistants/${field(form, "assistant_id")}/members/${field(form, "user_id")}`;
  const role = field(form, "role");
  const result = role ? await callApi("PUT", path, { role }) : await callApi("DELETE", path);
  return done(result, "Access updated.");
}
