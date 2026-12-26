import Link from "next/link";

import { ConfirmEmailForm } from "@/components/auth-forms";
import { safePath } from "@/lib/safe-path";
import { emailInToken } from "@/lib/token-email";

export default async function VerifyEmail({
  params,
  searchParams,
}: PageProps<"/verify-email/[token]">) {
  const { token } = await params;
  const next = safePath((await searchParams).next);
  const email = emailInToken(token);
  return (
    <>
      <h1>Confirm your email</h1>
      {email && <p>{email}</p>}
      <ConfirmEmailForm token={token} next={next} />
      <p>
        Did not sign up, or forgot it? <Link href="/forgot-password">Choose a new password</Link>,
        then sign in.
      </p>
    </>
  );
}
