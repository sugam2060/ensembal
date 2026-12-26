import Link from "next/link";

import { AuthCard } from "@/components/shared/auth-card";
import { GoogleButton } from "@/components/shared/google-button";
import { SignUpForm } from "@/components/SignupComponents/sign-up-form";
import { googleEnabled } from "@/lib/auth";
import { safePath } from "@/lib/safe-path";

export default async function Register({ searchParams }: PageProps<"/register">) {
  const next = safePath((await searchParams).next);
  return (
    <AuthCard
      title="Create your login"
      footer={
        <p>
          Already have one? <Link href={`/sign-in?next=${encodeURIComponent(next)}`}>Sign in</Link>
        </p>
      }
    >
      {googleEnabled && <GoogleButton next={next} />}
      <SignUpForm next={next} />
    </AuthCard>
  );
}
