import Link from "next/link";

import { AuthCard } from "@/components/shared/auth-card";
import { GoogleButton } from "@/components/shared/google-button";
import { RegisterWizard } from "@/components/SignupComponents/register-wizard";
import { SignUpForm } from "@/components/SignupComponents/sign-up-form";
import { googleMode } from "@/lib/google-mode";
import { safePath } from "@/lib/safe-path";

export default async function Register({ searchParams }: PageProps<"/register">) {
  const next = safePath((await searchParams).next);
  // Someone invited joins an organization that exists, so they only need a login.
  const invited = next.startsWith("/invite/");
  const google = googleMode();
  return (
    <AuthCard
      title={invited ? "Create your login" : "Register your organization"}
      footer={
        <p>
          Already have one? <Link href={`/sign-in?next=${encodeURIComponent(next)}`}>Sign in</Link>
        </p>
      }
    >
      {invited ? (
        <SignUpForm next={next} alternative={<GoogleButton mode={google} next={next} />} />
      ) : (
        <RegisterWizard next={next} google={google} />
      )}
    </AuthCard>
  );
}
