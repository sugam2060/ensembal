import Link from "next/link";

import { SignInForm } from "@/components/auth-forms";
import { googleEnabled } from "@/lib/auth";
import { safePath } from "@/lib/safe-path";

export default async function SignIn({ searchParams }: PageProps<"/sign-in">) {
  const next = safePath((await searchParams).next);
  return (
    <>
      <h1>Sign in</h1>
      <SignInForm next={next} google={googleEnabled} />
      <p>
        <Link href={`/register?next=${encodeURIComponent(next)}`}>Create a login</Link>
        {" · "}
        <Link href="/forgot-password">Forgot your password?</Link>
      </p>
    </>
  );
}
