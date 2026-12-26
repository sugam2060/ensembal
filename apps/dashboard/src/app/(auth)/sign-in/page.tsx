import Link from "next/link";

import { AuthCard } from "@/components/shared/auth-card";
import { GoogleButton } from "@/components/shared/google-button";
import { SignInForm } from "@/components/SigninComponents/sign-in-form";
import { googleMode } from "@/lib/google-mode";
import { safePath } from "@/lib/safe-path";

export default async function SignIn({ searchParams }: PageProps<"/sign-in">) {
  const next = safePath((await searchParams).next);
  return (
    <AuthCard
      title="Sign in"
      footer={
        <p>
          New here? <Link href={`/register?next=${encodeURIComponent(next)}`}>Register your organization</Link>
        </p>
      }
    >
      <GoogleButton mode={googleMode()} next={next} />
      <SignInForm next={next} />
    </AuthCard>
  );
}
