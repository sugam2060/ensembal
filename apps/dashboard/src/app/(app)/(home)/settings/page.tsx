import { headers } from "next/headers";

import { ChangePasswordForm } from "@/components/SettingsComponents/change-password-form";
import { ProfileForm } from "@/components/SettingsComponents/profile-form";
import { auth } from "@/lib/auth";
import { requireSession } from "@/lib/session";

export default async function AccountSettings() {
  const session = await requireSession("/settings");
  const logins = await auth.api.listUserAccounts({ headers: await headers() });
  // Someone who only signs in with Google has no password here to change.
  const hasPassword = logins.some((login) => login.providerId === "credential");
  return (
    <>
      <h1 className="text-xl font-semibold">Account settings</h1>
      <section className="space-y-3 rounded-lg border bg-card p-4">
        <h2 className="text-sm font-medium">Profile</h2>
        <ProfileForm name={session.user.name} />
      </section>
      <section className="space-y-3 rounded-lg border bg-card p-4">
        <h2 className="text-sm font-medium">Password</h2>
        {hasPassword ? (
          <ChangePasswordForm />
        ) : (
          <p className="text-sm text-muted-foreground">
            You sign in with Google, so there is no password to change here.
          </p>
        )}
      </section>
    </>
  );
}
