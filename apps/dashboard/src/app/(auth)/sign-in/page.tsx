import Link from "next/link";

import { AuthCard } from "@/components/shared/auth-card";
import { GoogleButton } from "@/components/shared/google-button";
import { SignInForm } from "@/components/SigninComponents/sign-in-form";
import { googleEnabled } from "@/lib/auth";
import { safePath } from "@/lib/safe-path";

export default async function SignIn({ searchParams }: PageProps<"/sign-in">) {
  const next = safePath((await searchParams).next);
  return (
    <AuthCard
      title="Sign in"
      footer={
        <p>
          New here? <Link href={`/register?next=${encodeURIComponent(next)}`}>Create a login</Link>
        </p>
      }
    >
      {googleEnabled && <GoogleButton next={next} />}
      <SignInForm next={next} />
    </AuthCard>
  );
}
